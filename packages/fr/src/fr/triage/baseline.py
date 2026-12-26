"""The commit a merged PR landed with, its landing baseline (spec 2026-12-batch-landing-evidence
R3-R6, R10).

Under quiet and stealth it is the placement branch's commit when the PR merged, which the forge's
push log of that branch tells (`fr.placement.pushlog`); under `repo` it is the PR's merge commit
on the default branch. The driver keeps what it found in `judgements.yaml` (`BaselineRecord`), so
a PR's commit is told once, while the log still reaches back to it; a kept record is checked
again each time it is used. What cannot be told is `Unknown`, and the gate stays with its walker.

Pure of the CLI: no `typer`, no `fr.commands`.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple
from urllib.parse import urlsplit

from fr.artifacts import paths
from fr.artifacts.layout import repo_rel
from fr.artifacts.view import ArtifactView, write_below
from fr.ghclient import HeadChange, UnsupportedForgeOperation
from fr.placement.pushlog import At, PushLog, PushLogReadError
from fr.settings import SettingsError
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout, repo_of_url
from fr.triage.model import BaselineRecord
from fr.triage.timestamps import parse_aware

if TYPE_CHECKING:
    from fr.acceptance.model import Walk
    from fr.journal.model import JournalEntry
    from fr.spec import Step

RETIRED_MATRIX = repo_rel("acceptance", "matrix.yaml")
"""The single acceptance matrix file of before the fragments: a ledger no longer reads it."""


class LandedPr(NamedTuple):
    """What the forge says of one merged PR: its head branch, its merged head and merge commit
    (`pr_view`), and its merge time (`mergedAt`, as `collect` read it; None when unread)."""

    repo: str
    number: int
    branch: str
    head: str
    merge_commit: str
    merged_at: str | None


@dataclass(frozen=True)
class Baseline:
    """A merged PR's landing baseline: the record of where its run was read."""

    record: BaselineRecord
    branch: str = ""
    """The PR's head branch as the forge names it now, which its run cursor names: never kept."""

    @property
    def commit(self) -> str:
        assert self.record.commit is not None  # a record with a reason is never a baseline
        return self.record.commit

    @property
    def feature(self) -> str | None:
        """The feature that owned the branch at the commit, by its id there (None under
        `repo`)."""
        return self.record.feature


@dataclass(frozen=True)
class Unknown:
    """Why a merged PR's baseline cannot be told. *record* is the record to keep when no later
    read can tell it either; None when one may, or when a record is kept already."""

    why: str
    record: BaselineRecord | None = None
    runs: tuple[str, ...] = ()
    """The runs on the branch, when more than one could be the PR's (`fr gate pass --run`)."""
    by_hand: bool = True
    """Whether `fr gate pass` may pass its gates here (stealth: the walker alone)."""
    cause: str = ""
    """What the once-only report keys on when *why* holds text that changes from read to read
    (a forge's message); empty when *why* is that already."""


class LandingReadError(TriageError):
    """What a merged PR's landing holds cannot be read: its gates are held, with the way out by
    hand, never read at the tip instead (review l-errors-r2)."""


class Cannot(NamedTuple):
    """Why a fact of a commit cannot be told; *final* when no later read can tell it."""

    why: str
    final: bool
    runs: tuple[str, ...] = ()


def log_source(view: ArtifactView) -> tuple[str | None, str]:
    """`(remote, branch)`: the repository whose push log tells where *view*'s placement branch
    was, and that branch. The remote is None under quiet (the product's own repository, `fr`),
    and the tracking repository's `origin` under stealth."""
    from fr.placement import stealth

    branch = (view.ref or "").removeprefix("refs/remotes/origin/")
    if view.placement != paths.STEALTH:
        return None, branch
    remote = stealth.origin_url(view.repo)
    if remote is None:  # never the product's own log instead (review l-errors-r1)
        raise SettingsError(f"the tracking repository's origin cannot be read in {view.repo}")
    return remote, branch


def forge_url(remote: str) -> str | None:
    """`https://<host>/<owner>/<name>` of a remote URL (https, ssh or scp-like), as a forge
    client is made for; None for a local path."""
    slug = repo_of_url(remote)
    if slug is None:
        return None
    host = urlsplit(remote).hostname if "://" in remote else remote.split("@", 1)[-1].split(":")[0]
    return f"https://{host}/{slug}" if host else None


def forge_cause(exc: BaseException) -> str:
    """A forge failure in words that do not change from read to read: its type and its kind
    (`fr.hostclient.forge_error_kind`), never its message (review l-errors-r6)."""
    from fr.hostclient import forge_error_kind

    return f"{type(exc).__name__}, {forge_error_kind(exc)}"


def push_log(read: Callable[[], Iterator[HeadChange]]) -> PushLog:
    """The push log *read* answers, every failure of the forge a reason that may pass, named by
    its kind (`forge_cause`) beside its words."""
    from fr.hostclient import FORGE_ERRORS

    def moves() -> Iterator[HeadChange]:
        try:
            yield from read()
        except UnsupportedForgeOperation as exc:
            raise PushLogReadError(f"the forge keeps no push log: {exc}") from exc
        except FORGE_ERRORS as exc:
            raise PushLogReadError(str(exc), cause=forge_cause(exc)) from exc
        except (OSError, ValueError) as exc:
            raise PushLogReadError(str(exc)) from exc

    return PushLog(moves())


def _git_says(root: Path, *args: str) -> bool | str:
    """Whether git answers yes (exit 0) or no (exit 1) to *args*; what it said when it could
    not answer (review l-errors-r3)."""
    from fr import git as frgit

    try:
        done = frgit.git_answer(root, *args)
    except frgit.GitUnavailableError as exc:
        return str(exc)
    if done.returncode in (0, 1):
        return done.returncode == 0
    return (done.stderr or done.stdout or f"exit {done.returncode}").strip()


def _names_pr(recorded: object, repo: str, number: int) -> bool:
    want = f"/{repo}/pull/{number}".lower()
    return isinstance(recorded, str) and recorded.rstrip("/").lower().endswith(want)


def landed_run(docs: Iterable[object], branch: str, repo: str, number: int) -> str | Cannot:
    """The run that delivered PR *repo*#*number*, among the run cursors *docs* (parsed, live
    and archived): the one whose cursor records this PR, in its `pr` or in what a step emitted
    as `pr`; when none does, the only run on *branch*, if it records no other PR. Anything else
    cannot be told (final: the cursors are read at a commit, which never changes)."""
    from fr.artifacts.emitted import emitted_in

    runs: dict[str, list[object]] = {}
    for doc in docs:
        if isinstance(doc, dict) and doc.get("branch") == branch and doc.get("run"):
            recorded = [p for p in (doc.get("pr"), *emitted_in(doc, "pr")) if p is not None]
            runs.setdefault(str(doc["run"]), []).extend(recorded)
    ours = sorted(r for r, prs in runs.items() if any(_names_pr(p, repo, number) for p in prs))
    if len(ours) == 1:
        return ours[0]
    names = tuple(sorted(runs))
    if ours:
        return Cannot(f"more than one run on branch {branch} records PR #{number}", True, names)
    if len(runs) == 1 and not next(iter(runs.values())):
        return names[0]
    if not runs:
        return Cannot(f"no run cursor names branch {branch}", True)
    return Cannot(
        f"no run on branch {branch} records PR #{number}, and the branch has "
        f"{'another' if len(runs) == 1 else 'more than one'} run",
        True,
        names,
    )


def _read_at(
    checkout: Checkout, view: ArtifactView, pr: LandedPr, commit: str
) -> tuple[str | None, str] | Cannot:
    """`(feature, run)` read at *commit*, or why they cannot be: final when the commit was
    read and holds no answer (it never changes), not when the read itself failed."""
    from fr.triage.errors import TriageError
    from fr.triage.ledger import read_cursors

    try:
        feature = None
        if view.placement != paths.REPO:
            feature = view.feature_of(pr.branch, commit=commit)
            if feature is None:
                return Cannot(f"no feature owned branch {pr.branch} at {commit[:12]}", True)
        docs = [d for _, d in read_cursors(checkout, commit, branch=pr.branch, view=view,
                                           landed=commit)]  # fmt: skip
        retired = view.placement == paths.REPO and (
            view.show("acceptance", "matrix.yaml", branch=pr.branch, commit=commit) is not None
        )
    except (SettingsError, TriageError) as exc:
        return Cannot(f"what was there at {commit[:12]} cannot be read ({exc})", False)
    if retired:
        return Cannot(f"the merge commit {commit[:12]} keeps its rows in {RETIRED_MATRIX}", True)
    run = landed_run(docs, pr.branch, pr.repo, pr.number)
    return run if isinstance(run, Cannot) else (feature, run)


def _held(view: ArtifactView, checkout: Checkout, commit: str) -> str | None:
    """Why *commit* is no baseline here: not in the clone, or no ancestor of the fetched tip
    it is read below; None when it is one."""
    if view.placement == paths.REPO:
        root, tip = checkout.path, f"origin/{checkout.default_branch()}"
        where = "the default branch"
    else:
        try:
            root, tip, where = view.repo, view.tip(), f"the fetched {view.ref}"
        except SettingsError as exc:
            return str(exc)
    for args, no in (
        (("rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}"), "is not in the clone"),
        (("merge-base", "--is-ancestor", commit, tip), f"is not on {where}"),
    ):
        said = _git_says(root, *args)
        if isinstance(said, str):
            return f"git could not check commit {commit[:12]} ({said})"
        if not said:
            return f"commit {commit[:12]} {no}"
    return None


def _same_time(one: str, two: str | None) -> bool:
    return parse_aware(one) is not None and parse_aware(one) == parse_aware(two)


def _checked(
    checkout: Checkout, view: ArtifactView, pr: LandedPr, kept: BaselineRecord
) -> Baseline | Unknown:
    """*kept* when it is this PR's and still holds; else why not (the record stays)."""
    for named, mine in (("merged head", kept.head == pr.head),
                        ("merge time", _same_time(kept.merged_at, pr.merged_at)),
                        ("merge commit", kept.merge_commit == pr.merge_commit),
                        ("placement", kept.placement == view.placement)):  # fmt: skip
        if not mine:
            return Unknown(f"the kept baseline of {pr.repo}#{pr.number} names another {named}")
    if kept.commit is None:
        assert kept.reason is not None
        return Unknown(kept.reason, runs=tuple(kept.runs))
    if (why := _held(view, checkout, kept.commit)) is not None:
        return Unknown(f"the kept baseline does not hold: {why}")
    read = _read_at(checkout, view, pr, kept.commit)
    if isinstance(read, Cannot):
        return Unknown(f"the kept baseline does not hold: {read.why}", runs=read.runs)
    if read != (kept.feature, kept.run):
        return Unknown(
            f"the kept baseline names feature {kept.feature} and run {kept.run}, but "
            f"{kept.commit[:12]} holds {read[0]} and {read[1]}"
        )
    return Baseline(kept, pr.branch)


def find_baseline(
    checkout: Checkout,
    view: ArtifactView,
    pr: LandedPr,
    *,
    kept: BaselineRecord | None,
    log: Callable[[], PushLog],
) -> Baseline | Unknown:
    """*pr*'s landing baseline: *kept*, the record the driver keeps for it, when it holds;
    else under `repo` the merge commit, and under quiet and stealth the commit that *log*,
    the push log of `log_source(view)`, says the placement branch was at when the PR merged.
    *log* is asked only when no record is kept."""
    if not pr.head or not pr.merge_commit or not pr.branch:
        return Unknown(
            f"the forge names no merged head, merge commit or head branch of PR #{pr.number}"
        )
    if kept is not None:
        return _checked(checkout, view, pr, kept)
    if pr.merged_at is None:
        return Unknown("the merge time is not known")

    def record(
        commit: str | None,
        feature: str | None = None,
        run: str | None = None,
        reason: str | None = None,
        runs: tuple[str, ...] = (),
    ) -> BaselineRecord:
        return BaselineRecord.model_validate({
            "repo": pr.repo, "pr": pr.number, "head": pr.head, "merge_commit": pr.merge_commit,
            "merged_at": pr.merged_at, "placement": view.placement, "commit": commit,
            "feature": feature, "run": run, "reason": reason, "runs": list(runs),
        })  # fmt: skip

    if view.placement == paths.REPO:
        commit = pr.merge_commit
    else:
        try:
            tip = view.tip()
        except SettingsError as exc:
            return Unknown(str(exc))
        told = log().at(pr.merged_at, tip)
        if not isinstance(told, At):
            kept_reason = record(None, reason=told.why) if told.final else None
            return Unknown(told.why, kept_reason, cause=told.cause)
        commit = told.commit
    if (why := _held(view, checkout, commit)) is not None:
        return Unknown(why)
    read = _read_at(checkout, view, pr, commit)
    if isinstance(read, Cannot):
        kept_reason = record(None, reason=read.why, runs=read.runs) if read.final else None
        return Unknown(read.why, kept_reason, runs=read.runs)
    feature, run = read
    return Baseline(record(commit, feature, run), pr.branch)


# --- what the baseline holds already (R7) ----------------------------------------------------


@dataclass(frozen=True)
class Evidence:
    """What a landing baseline holds already, which an automatic pass counts for nothing (spec
    2026-12-batch-landing-evidence R7): each row's walks, from every acceptance fragment; the ids
    of the run's spec-journal entries, but not the latest entry of a Test Plan step that is still
    owed there, so a later record that settles it counts; and the ids of its plan-journal
    entries, which hold the ops' evidence. What belongs before the merge counts: the evidence of
    a pre-merge op, and the n/a of a step that declares nothing to walk (`judged`)."""

    walks: Mapping[str, frozenset[Walk]]
    outcomes: frozenset[str]
    op_entries: frozenset[str]
    steps: frozenset[int] = frozenset()
    """The Test Plan steps whose outcome there is left out (recorded, and not still owed)."""
    pre_merge_ops: frozenset[str] = frozenset()
    """The ops the delivered plan gives `phase: pre-merge`: none of their evidence is left out."""
    nothing_to_walk: Mapping[int, tuple[Step, frozenset[str]]] = field(default_factory=dict)
    """Step number -> (the step of the delivered spec, which declares nothing to walk, and the
    ids of its n/a there)."""

    @property
    def every_walk(self) -> frozenset[Walk]:
        """Every walk there, whichever row it was on: a row may have another id since."""
        return frozenset(w for each in self.walks.values() for w in each)

    def op_entries_of(self, op: str) -> frozenset[str]:
        """The entries left out for *op*: none for a pre-merge op."""
        return frozenset() if op in self.pre_merge_ops else self.op_entries

    def judged(self, steps: Mapping[int, Step]) -> Evidence:
        """This, for the Test Plan *steps* being judged (by number): the n/a of a step that
        declared nothing to walk at the landing counts when the very same step (its number,
        text, gate tag and pointers) is judged now (reviews p2-r12, p2-r13, p2-r16)."""
        same = {n for n, (was, ids) in self.nothing_to_walk.items() if ids and steps.get(n) == was}
        ids = {i for n in same for i in self.nothing_to_walk[n][1]}
        return replace(self, outcomes=self.outcomes - ids, steps=self.steps - same)


@dataclass(frozen=True)
class _Landed:
    """What a baseline's commit holds of the run, copied once into *root*, laid out as a `repo`
    checkout below the present artifact root; what its feature recorded after its merge is
    below `root / AFTER / <scope>` (none under `repo`)."""

    root: Path
    spec: str | None
    plan: str | None
    spec_slugs: frozenset[str]
    plan_names: frozenset[str]


AFTER = "after-merge"


def landed_evidence(
    checkout: Checkout,
    view: ArtifactView,
    baseline: Baseline,
    *,
    branch: str,
    spec: str | None,
    plan: str | None,
) -> Evidence:
    """What *baseline*'s commit holds already for the run on *branch*, whose spec and plan
    directory are *spec* and *plan* at the tip (`_landed`). A fragment or journal that cannot
    be read there is a `LandingReadError`, never an empty set; the one exception is a fragment
    in an `after-merge/`, which the fold skips too (`fr.acceptance.walks.view_walks`)."""
    from fr.ops.holds import effective_step_entries, fold_step_outcomes

    try:
        with _landed(checkout, view, baseline, branch, spec, plan) as landed:
            walks = _walks(view, baseline, landed)
            told = _entries(landed, "spec", landed.spec_slugs)
            ops = _entries(landed, "plan", landed.plan_names)
            steps = _nothing_to_walk(landed)
            pre_merge = _pre_merge_ops(landed)
    except LandingReadError:
        raise
    except (TriageError, OSError, ValueError) as exc:  # a text that is not UTF-8 among them
        raise LandingReadError(str(exc)) from exc
    latest = effective_step_entries(told)
    kinds = fold_step_outcomes(told)
    owed = {e.id for n, e in latest.items() if kinds[n] != "discovery"}
    nas = {n: (s, frozenset(e.id for e in told if _na_of(e, n))) for n, s in steps.items()}
    return Evidence(
        {r: frozenset(w) for r, w in walks.items()},
        frozenset(e.id for e in told if e.id not in owed),
        frozenset(e.id for e in ops),
        frozenset(n for n, e in latest.items() if e.id not in owed),
        pre_merge,
        nas,
    )


@contextmanager
def _landed(
    checkout: Checkout,
    view: ArtifactView,
    baseline: Baseline,
    branch: str,
    spec: str | None,
    plan: str | None,
) -> Iterator[_Landed]:
    """Everything of the run that *baseline*'s commit holds, copied once: the spec and the plan
    its cursor there names, live or archived; the journals of those and of the tip's *spec* and
    *plan* (a spec or plan renamed since keeps its journal, review p2-r5); under `repo` every
    acceptance fragment. A merge commit below the old artifact root is copied to the present
    root's names (reviews p2-r2, p2-r15)."""
    import tempfile

    from fr.acceptance.model import archive_twin
    from fr.archive import spec_slug_of
    from fr.journal.model import journal_kinds, journal_read_rels
    from fr.placement.view import PlacementView
    from fr.triage.runview import triage_errors

    commit = baseline.commit
    landed_spec, landed_plans = _names_at(checkout, view, baseline, branch)
    slugs = frozenset(spec_slug_of(Path(s)) for s in (landed_spec, spec) if s)
    names = frozenset(Path(p).name for p in (*landed_plans[:1], plan) if p)
    rels = [s for s in (landed_spec, archive_twin(landed_spec) if landed_spec else None) if s]
    rels += landed_plans
    for scope, each in (("spec", slugs), ("plan", names)):
        rels += [r.as_posix() for n in each for r in journal_read_rels(scope, n)]  # type: ignore[arg-type]
    with tempfile.TemporaryDirectory(prefix="fr-landed-") as tmp, triage_errors():
        root = Path(tmp)
        if isinstance(view, PlacementView) and baseline.feature:
            view.of_feature(baseline.feature).snapshot(rels, root, branch=branch, commit=commit)
            for scope, each in (("spec", slugs), ("plan", names)):
                kind = journal_kinds(scope)[0]  # by name: one plan journal per plan (l-errors-r7)
                found = (
                    view.ledger_named(kind, f"{n}.md", feature=baseline.feature, commit=commit)
                    for n in sorted(each)
                )
                write_below(root / AFTER / scope, dict(f for f in found if f is not None))
        else:
            rels.append(repo_rel("acceptance-fragment"))
            olds = [o for r in rels if (o := paths.to_old_root(r)) is not None]
            view.snapshot([*rels, *olds], root, branch=branch, commit=commit)
            old = root / paths.OLD_ARTIFACT_ROOT
            for f in sorted(old.rglob("*")) if old.is_dir() else ():
                dest = root / paths.ARTIFACT_ROOT / f.relative_to(old)
                if f.is_file() and not dest.exists():  # the present root's file is the one read
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    f.rename(dest)
        plan_dir = next((p for p in landed_plans if (root / p).is_dir()), None)
        yield _Landed(root, landed_spec, plan_dir, slugs, names)


_LANDED_WALKS: dict[tuple[str, str, str], Mapping[str, frozenset[Walk]]] = {}
"""The walks of a placement commit, by (repository, prefix, commit): what a commit holds never
changes, so each is read once in a process (review l-security-r4). Kept to `_LANDED_KEEP`."""

_LANDED_KEEP = 64


def _walks(
    view: ArtifactView, baseline: Baseline, landed: _Landed
) -> Mapping[str, frozenset[Walk]]:
    """Row id -> the walks at the commit: under quiet and stealth from every feature's
    fragments there (`view_walks`) and every version of them the commit reaches, which is what
    the fold reads of a feature as it merged (review l-security-r1); under `repo` from the
    fragments copied."""
    from fr.acceptance.model import AcceptanceError
    from fr.acceptance.walks import fragment_walks, view_walks
    from fr.placement.view import PlacementView
    from fr.triage.errors import TriageError
    from fr.triage.runview import triage_errors

    folder = repo_rel("acceptance-fragment")
    try:
        if isinstance(view, PlacementView):
            key = (str(view.repo), view.prefix, baseline.commit)
            if key not in _LANDED_WALKS:
                at = replace(view, ref=baseline.commit)
                with triage_errors():
                    walks, versions = view_walks(at), at.fragment_versions()
                for v in versions:
                    with contextlib.suppress(AcceptanceError):  # no walk of it counts then
                        for row, each in fragment_walks([(v.path, v.text)]).items():
                            walks.setdefault(row, set()).update(each)
                if len(_LANDED_WALKS) >= _LANDED_KEEP:
                    del _LANDED_WALKS[next(iter(_LANDED_WALKS))]
                _LANDED_WALKS[key] = {r: frozenset(w) for r, w in walks.items()}
            return _LANDED_WALKS[key]
        files = sorted((landed.root / folder).glob("*.yaml"))
        walks = fragment_walks((f"{folder}/{f.name}", f.read_text()) for f in files)
        return {r: frozenset(w) for r, w in walks.items()}
    except AcceptanceError as exc:
        raise TriageError(
            f"the acceptance fragments at {baseline.commit[:12]} cannot be read ({exc}); a walk "
            "there cannot be told apart from one recorded after the landing"
        ) from exc


def _entries(landed: _Landed, scope: str, names: Iterable[str]) -> list[JournalEntry]:
    """The entries of the run's *scope* journals named *names*, live and archived, then what
    its feature recorded after its merge."""
    from fr.journal.model import JournalParseError, journal_read_rels, parse_journal
    from fr.triage.errors import TriageError

    after = landed.root / AFTER / scope
    rels = [r.as_posix() for n in sorted(names) for r in journal_read_rels(scope, n)]  # type: ignore[arg-type]
    rels += [o for r in rels if (o := paths.to_old_root(r))]  # one not moved beside it (p2-r17)
    rels += sorted(f.relative_to(landed.root).as_posix() for f in after.glob("*"))
    entries: list[JournalEntry] = []
    for rel in rels:
        if (landed.root / rel).is_file():
            try:
                entries += parse_journal((landed.root / rel).read_text())
            except JournalParseError as exc:
                raise TriageError(
                    f"the {scope} journal {rel} at the landing cannot be read ({exc}); what it "
                    "held cannot be told apart from what came after"
                ) from exc
    return entries


def _nothing_to_walk(landed: _Landed) -> dict[int, Step]:
    """Step number -> each Test Plan step the delivered spec declares as nothing to walk
    (`fr.spec.declares_nothing_to_walk`), whose n/a `deliver` records before the merge."""
    from fr.acceptance.model import archive_twin
    from fr.spec import TestPlanHeadingError, declares_nothing_to_walk, test_plan_steps

    places = [s for s in (landed.spec, archive_twin(landed.spec) if landed.spec else None) if s]
    found = next((landed.root / s for s in places if (landed.root / s).is_file()), None)
    try:
        steps = test_plan_steps(found.read_text()) if found is not None else []
    except TestPlanHeadingError:
        return {}
    return {s.n: s for s in steps if declares_nothing_to_walk(s)}


def _pre_merge_ops(landed: _Landed) -> frozenset[str]:
    """The ops the delivered plan gives `phase: pre-merge`. Ops that cannot be read there
    exempt none: their gate's own check then says it cannot read them (review p2-r14)."""
    from fr.ops.load import OpsLoadError, load_ops

    if landed.plan is None:
        return frozenset()
    try:
        ops = load_ops(landed.root / landed.plan, landed.root).ops
    except OpsLoadError:
        return frozenset()
    return frozenset(lo.op.id for lo in ops if lo.op.phase == "pre-merge")


def _na_of(entry: JournalEntry, step: int) -> bool:
    """Whether *entry* records the outcome n/a of *step*, as `fr closeout outcome --na` and
    `deliver` title it."""
    from fr.journal.model import STEP_OUTCOME_RE

    found = STEP_OUTCOME_RE.match(entry.id)
    return (
        found is not None and int(found.group(1)) == step and entry.kind == "discovery"
        and entry.resolves is None and entry.title == f"Test Plan step {step}: n/a"
    )  # fmt: skip


def _names_at(
    checkout: Checkout, view: ArtifactView, baseline: Baseline, branch: str
) -> tuple[str | None, tuple[str, ...]]:
    """`(spec, plan directories)` the baseline's run names in its cursor at the baseline's
    commit, the plan's live place then its archived one: what landed is those, whatever the
    run names at the tip (review p2-r5)."""
    from fr.placement.view import PlacementView
    from fr.requirements import run_spec
    from fr.run.model import RunStateError, parse_run_state
    from fr.triage.errors import TriageError
    from fr.triage.ledger import _plan_paths, _within, read_cursors

    commit, run = baseline.commit, baseline.record.run
    if isinstance(view, PlacementView) and baseline.feature:
        view = view.of_feature(baseline.feature)
    for text, doc in read_cursors(checkout, commit, branch=branch, view=view, landed=commit):
        if isinstance(doc, dict) and doc.get("run") == run and doc.get("branch") == branch:
            try:
                state = parse_run_state(text)
            except RunStateError as exc:
                raise TriageError(f"the cursor of run {run} at {commit[:12]}: {exc}") from exc
            spec = run_spec(state)
            if spec:  # never a file outside the specs (review l-security-r3)
                _within(spec, ("spec", "spec-archived"), "spec")
            return spec, _plan_paths(state)
    raise TriageError(f"the cursor of run {run} is not at {commit[:12]}, where it landed")
