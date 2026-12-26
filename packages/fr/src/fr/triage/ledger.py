"""The gated rows of a landed batch, read on the default branch (spec 2026-10-14-exit-gates
R13, R14, §D `drive_pass` step 2).

The driver never recomputes WHICH gates hold a batch: the merged PR's `gate:*` labels
say that (`fr.labels.held_gates`). What only the repo can say is which matrix rows each
gate gates, which issues those rows cite (they get `fr:awaiting-live`), whether every
one of them reads `walked` yet (the rows-walked pass), and whether any row inherits the
run-level gate (a run gate no row inherits passes only explicitly, p4-r3). Those are
read from the default branch, where the walk's `set-status` lands.

The read adds no worktree (p4-r7): the cursor is read with `Checkout.show`, and only
the files the exit needs (the spec, the matrix, `.fr/`, the repo's strategy and
workflow manifests) are copied with `Checkout.snapshot_paths`, modes kept, into a
temporary directory. This module starts no process. The exit itself is
`fr.verification.exit.run_exit` over that copy, the one function every consumer reads.

Under quiet and stealth the copy holds the run's feature as it merged. What was recorded after
it, a walk or a Test Plan outcome, is in the feature's `after-merge/` (spec
2026-12-12-fr-branch-layout R5), and a row may be in another feature's: so what a fold of those
says is added to the copy's rows (`_recorded_rows`), and that journal's outcomes to its
journal.
"""

from __future__ import annotations

import contextlib
import tempfile
from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from fr.acceptance.walks import latest_walk, row_walked
from fr.artifacts import paths
from fr.artifacts.layout import file_rel, repo_rel
from fr.artifacts.paths import KIND_DIRS, LEGACY_CONFIG
from fr.artifacts.view import ArtifactView, FileProblem, FragmentVersion
from fr.config.space import SPACE_DIR
from fr.run.cursors import check_cursor_run
from fr.triage.baseline import Baseline, Evidence, LandingReadError, Unknown, landed_evidence
from fr.triage.batch_drive import find_run
from fr.triage.batch_drive_types import GatedRow, GateLedger
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.runview import commit_for, triage_errors, view_of

if TYPE_CHECKING:
    from fr.acceptance.fold import Effective
    from fr.acceptance.model import Row, Walk
    from fr.placement.merged import MergedPr
    from fr.run.model import RunState
    from fr.spec import Step
    from fr.verification.exit import Exit

ARCHIVED_RUNS_DIR = KIND_DIRS["run-archived"]

ARTIFACT_INPUTS = (KIND_DIRS["acceptance-fragment"],)
"""What `run_exit` reads of the run's artifacts besides the spec and the plan: the acceptance
fragments (folded in memory in the snapshot, spec 2026-11-04 R17), read through the view."""

EXIT_INPUTS = (
    SPACE_DIR,
    LEGACY_CONFIG["verification"],
    LEGACY_CONFIG["workflow"],
)
"""What `run_exit` reads besides the artifacts: the remap and the
install contract (`.fr/`, which holds the repo's own strategy and workflow manifests since
S1 R9), and those manifests' old paths (R13). The plan
dir (live and archived) is added per run, so the fr-ops R13 promotion reads its ops."""


@dataclass(frozen=True)
class LedgerRead:
    """A run's gated rows on the default branch, its run-level gate, and whether any row
    citing the spec inherits that gate (its kind is the run's, with no row gate line)."""

    rows: tuple[GatedRow, ...]
    run_gate: str
    run_gate_inherited: bool
    ops_promoted: bool = False
    """`ops-post` holds because the run's plan has ops (fr-ops R13): its pass is `fr gate
    pass`'s, which folds the op evidence, never the walked rows'."""
    promoted: frozenset[str] = frozenset()
    """The ops-post instances the plan's ops promote (R2a): walked rows never pass these."""
    promotion_unknown: bool = False
    """The plan's ops could not be read: walked rows pass no ops-post instance (l-errors-r4)."""
    run: str | None = None
    """The run id, named in a refused pass's walker command."""
    envs: tuple[str, ...] | None = ()
    """The spec's declared environments, in order (spec 2026-11-29-tester-gate-walker R6a):
    the order a pass of an environment-scoped instance is checked in. None: no run names
    the branch, so no environment is known."""
    blockers: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    """With `gated_rows_at(..., blockers=True)`: per post-merge gate instance of the run's
    exit, the lines `fr.ops.holds.gate_blockers` gives, the check `fr gate pass --run` makes
    (spec 2026-12-01-gate-blockers-shared R1); an empty tuple holds nothing."""
    blockers_unknown: Mapping[str, str] = field(default_factory=dict)
    """The instances whose blockers could not be computed, each with the reason."""


NO_RUN = LedgerRead((), "none", False, envs=None)


def read_into(ledger: GateLedger, read: LedgerRead | Unknown) -> GateLedger:
    """*ledger* with what *read* says of its PR's gates: the rows and what holds them, or why
    the commit the PR landed with cannot be told (spec 2026-12-batch-landing-evidence R6). The
    one copy both routes of the driver make."""
    if isinstance(read, Unknown):
        return replace(ledger, unknown=read.why, unknown_runs=read.runs, by_hand=read.by_hand,
                       unknown_cause=read.cause or read.why)  # fmt: skip
    return replace(
        ledger,
        rows=read.rows,
        run_gate=read.run_gate,
        run_gate_inherited=read.run_gate_inherited,
        ops_promoted=read.ops_promoted,
        promoted=read.promoted,
        promotion_unknown=read.promotion_unknown,
        run=read.run,
        envs=read.envs,
        blockers=read.blockers,
        blockers_unknown=read.blockers_unknown,
    )


def unread_landing(landing: Baseline, exc: LandingReadError) -> Unknown:
    """What the driver's routes say when what *landing* holds cannot be read: each held gate is
    reported with the way out by hand, never read at the tip instead (review l-errors-r2)."""
    return Unknown(str(exc), by_hand=landing.record.placement != "stealth")


def _within(path: str, kinds: tuple[str, ...], what: str) -> str:
    """*path* when it sits below one of *kinds*' directories (no `..`): a cursor on the
    unreviewed fr branch names artifacts, never a configuration path the exit would then read
    as the reviewed tier's (review p2-r2). Else a `TriageError`."""
    from pathlib import PurePosixPath

    dirs = [KIND_DIRS[k] for k in kinds]
    if ".." in PurePosixPath(path).parts or not any(path.startswith(f"{d}/") for d in dirs):
        raise TriageError(
            f"the run's {what} {path!r} is outside {' and '.join(dirs)}: a cursor names "
            "artifacts, never configuration, so it is not read"
        )
    return path


def _plan_paths(state: object) -> tuple[str, ...]:
    """The run's emitted plan dir and its archived twin, as snapshot paths."""

    steps = getattr(state, "steps", {})
    plan = next(
        (r.emitted["plan"] for r in steps.values() if r.emitted and "plan" in r.emitted), None
    )
    if not plan:
        return ()
    _within(plan, ("plan", "plan-archived"), "plan")
    return (plan.rstrip("/"), repo_rel("plan-archived", Path(plan).name))


Cursors = list[tuple[str, object]]
"""Every run cursor at a ref, live and archived, as `(text, parsed document)`."""


def read_cursors(
    checkout: Checkout,
    ref: str,
    *,
    branch: str | None = None,
    view: ArtifactView | None = None,
    landed: str | None = None,
) -> Cursors:
    """Every live and archived run cursor at *ref* (gh#1399: the close-out archives a run
    before its post-merge gate passes, and the rows it gates still owe). A caller reading
    many branches at one ref reads them once (spec 2026-11-28-tester-gate-auto-pass); one
    reading a single branch names it, and only that feature's cursors are read.

    A cursor's `run` in the parsed document is its checked id (`fr.run.cursors.checked_run_id`,
    #2052): its own field where the layout files that id at the cursor's path, else the name the
    layout serves it by. A cursor that names another run (two features of one branch, #2045) is
    never read as that run, so no reader dedupes it into one. *landed*: under quiet and
    stealth, the placement's commit to read at instead of its tip (`commit_for`)."""
    texts: Cursors = []
    view = view_of(checkout, view)
    commit = commit_for(view, ref, landed)
    with triage_errors():
        for kind in ("run", "run-archived"):
            if branch is None:
                problems: list[FileProblem] = []
                owners: dict[str, str | None] = {}
                found = {}
                for fid, files in view.every(kind, commit=commit, problems=problems).items():
                    for name, text in files.items():
                        found[name] = text
                        owners[name] = fid
                for p in problems:  # R4: a malformed cursor fails every ledger read at its ref
                    if p.key.endswith(".yaml"):
                        raise TriageError(
                            f"run cursor {file_rel(kind, p.key)} at {ref} cannot be read: {p.why}"
                        )
            else:
                found = view.files(kind, branch=branch, commit=commit)
                # The feature `files` read them from, by the layout's rule, even when two
                # features hold the branch (#2055): a converted cursor keeps its old id.
                owners = dict.fromkeys(found, view.feature_of(branch, commit=commit))
            for name, text in found.items():
                if not name.endswith(".yaml"):
                    continue
                where = file_rel(kind, name)
                try:
                    doc = yaml.safe_load(text)
                except yaml.YAMLError as exc:
                    raise TriageError(f"run cursor {where} at {ref} cannot be read: {exc}") from exc
                if not isinstance(doc, dict):
                    raise TriageError(
                        f"run cursor {where} at {ref} cannot be read: "
                        f"not a mapping ({type(doc).__name__})"
                    )
                check_cursor_run(view, owners.get(name), name, doc, commit=commit)
                texts.append((text, doc))
    return texts


def _run_text(
    checkout: Checkout, ref: str, branch: str, view: ArtifactView
) -> tuple[str, str] | None:
    """`(run id, cursor text)` of the cursor at *ref* naming *branch*; None when none does. A
    read with a landing baseline takes the run it names (`_baseline_run`)."""
    texts = read_cursors(checkout, ref, branch=branch, view=view)
    found = find_run([doc for _, doc in texts], branch)
    if found is None:
        return None
    run, _ = found
    text = next(
        t
        for t, doc in texts
        if isinstance(doc, dict) and doc.get("run") == run and doc.get("branch") == branch
    )
    return run, text


def _baseline_run(
    checkout: Checkout,
    ref: str,
    branch: str,
    baseline: Baseline,
    texts: Cursors | None,
    view: ArtifactView,
) -> tuple[str, str]:
    """`(run id, cursor text)` of the run *baseline* names on *branch*, read where the baseline
    says (*texts* when the caller holds that read); a `TriageError` when it is not there."""
    run = baseline.record.run
    if texts is None:
        texts = read_cursors(checkout, ref, branch=branch, view=view, landed=baseline.commit)
    for text, doc in texts:
        if isinstance(doc, dict) and doc.get("run") == run and doc.get("branch") == branch:
            return str(run), text
    raise LandingReadError(
        f"the cursor of run {run}, which landed on branch {branch}, is not there"
    )


@contextmanager
def _landing_reads(run: str, commit: str | None) -> Iterator[None]:
    """What is read inside is what a merged PR's landing *commit* holds (None: no landing, or
    `repo`, whose run is read at the tip): any failure there is a `LandingReadError`, so the
    gate is held with the way out by hand, since no repair at the tip reaches that commit
    (reviews l-errors-r2, l-errors-r5). What a tip holds stays a `TriageError`."""
    from fr.acceptance.model import AcceptanceError
    from fr.run.model import RunStateError
    from fr.settings import SettingsError
    from fr.verification.spec_section import SectionError

    if commit is None:
        yield
        return
    try:
        yield
    except LandingReadError:
        raise
    except (TriageError, RunStateError, SectionError, AcceptanceError, SettingsError, OSError,
            ValueError) as exc:  # fmt: skip
        raise LandingReadError(
            f"run {run} as it landed at {commit[:12]} cannot be read: {exc}"
        ) from exc


def _configuration(checkout: Checkout, ref: str, runbook: tuple[str, ...], root: Path) -> None:
    """The repo's configuration into *root*, from where its placement keeps it (the product
    *ref* under `repo`, the configuration branch's tip under quiet and stealth, review p2-r1),
    and the *runbook* files from the product *ref*; the copy's own git repository is made last,
    so it holds all of them. A space that cannot be read is a `TriageError`."""
    from fr.config.space import config_space

    with triage_errors():
        space = config_space(checkout.path)
        if space.ref is not None:
            space.snapshot(root)
    product = runbook if space.ref is not None else (*EXIT_INPUTS, *runbook)
    checkout.snapshot_paths(ref, product, root)


class _Offline:
    """The merged PRs of a reader that asks no forge: their labels are unread, so a ledger
    walk counts only for the gate whose own label it waits for."""

    def merged_prs(self, branch: str) -> list[MergedPr]:
        raise RuntimeError("this reader asks no forge")


_FOLDS: dict[tuple[object, ...], tuple[Effective, frozenset[str]]] = {}
"""The folds `_recorded_rows` made, each with the features that merged, at the last pair
of tips (the clone, the default ref's tip, the placement's tip), by what else it was asked: a
pass asks for each loose PR again."""


_VERSIONS: dict[tuple[str, str], list[FragmentVersion]] = {}
"""`ArtifactView.fragment_versions` at the last placement tip asked about."""


def forget_folds() -> None:
    """Forget the folds kept: a label changed, which no tip shows."""
    _FOLDS.clear()


def _recorded_rows(
    checkout: Checkout,
    ref: str,
    view: ArtifactView,
    own: str,
    spec: str,
    root: Path,
    *,
    offline: bool,
    pin: str | None = None,
) -> Effective | None:
    """The copy *root*'s own rows with what was recorded elsewhere about the rows citing
    *spec*, or None when no ledger and no other feature ever named one: the copy then says
    all there is.

    The fold of the other features, as PUSHED (a local placement worktree may be behind the
    fetched ref), only ever ADDS to the copy (operator decision, #2005): it brings the rows of
    other roots, and re-judges a row of the copy only by what a ledger or another merged
    feature said of that very row (`_rejudged`). So a fold that misses something, such as a
    feature git finds no merge of, can hide no row. What is said of a row the fold does not
    know cannot be judged: that row is unwalked.

    *own* is the run's feature, by its id at the tip. *pin*: the placement commit (in the clean
    layout) its PR landed with: the fold reads *own*'s fragments there (spec
    2026-12-batch-landing-evidence R1), never where commit dates freeze them, since a date says
    nothing of when a commit was pushed."""
    from fr.acceptance.fold import effective, fold_of_space
    from fr.placement.merged import merged_features
    from fr.placement.view import PlacementView

    if not isinstance(view, PlacementView):
        return None
    said = _said_elsewhere(view, spec, own)
    others = frozenset(s.feature for s in said)
    if not others:
        return None
    tips = (str(checkout.path), checkout.rev_parse(ref), view.tip())
    key = (*tips, own, others, offline, pin)
    if key not in _FOLDS:
        for old in [k for k in _FOLDS if k[:3] != tips]:
            del _FOLDS[old]
        layout = view.on_disk()
        if pin and own:  # its spec, cursors and rows as it landed, whatever the dates say
            layout = replace(layout, pins={own: pin})
        _FOLDS[key] = (
            fold_of_space(
                checkout.path, layout, forge=_Offline() if offline else None,
                only=others | {own},
            ),
            frozenset(f.feature for f in merged_features(layout, checkout.path).features),
        )  # fmt: skip
    (found, merged), copy = _FOLDS[key], effective(root)
    known = found.owners.keys()
    heard: dict[str, set[Walk]] = {}
    for s in said:
        if s.ledger or s.feature in merged:
            for rid in s.amended:
                heard.setdefault(rid, set()).update(s.walks.get(rid, ()))
    own_rows = {r.id: r for r in copy.matrix.rows}

    def judged(read: Row) -> Row:
        own = own_rows.get(read.id)
        return read if own is None else _rejudged(own, read, heard.get(read.id))

    rows = [judged(r) for r in found.matrix.rows]
    rows += [
        r.model_copy(update={"status": "walk-owed", "walks": ()}) if r.id in heard else r
        for r in copy.matrix.rows
        if r.id not in known
    ]
    base = copy.matrix if copy.matrix.rows else found.matrix
    return replace(
        found,
        matrix=base.model_copy(update={"rows": type(base.rows)(rows)}),
        owners={**copy.owners, **found.owners},
        contested=found.contested | (copy.contested - known),
        awaiting={
            rid: tuple(replace(a, row=judged(a.row)) for a in each if row_walked(judged(a.row)))
            for rid, each in found.awaiting.items()
        },
    )


def _rejudged(own: Row, read: Row, walks: Collection[Walk] | None) -> Row:
    """The copy's row *own* as the fold's *read* may re-judge it: not at all when nothing
    outside the run's feature root amended it (*walks* None), else up to walked only by one of
    the *walks* recorded there for it, the latest of both rows, or down from walked. What
    gates the row stays *own*'s: the frozen root the fold reads may be older than the copy."""
    if walks is None:
        return own
    update: dict[str, object] = {"issues": tuple(dict.fromkeys((*own.issues, *read.issues)))}
    up = row_walked(read) and latest_walk((*own.walks, *read.walks)) in {*read.walks} & {*walks}
    if up or (row_walked(own) and not row_walked(read)):
        update |= {"status": read.status, "walks": read.walks, "notes": read.notes}
    return own.model_copy(update=update)


@dataclass(frozen=True)
class _Said:
    """What one version of a fragment outside the run's own feature root says of the rows
    citing the run's spec."""

    feature: str
    ledger: bool
    amended: frozenset[str]
    walks: Mapping[str, Collection[Walk]]
    """Row id -> the walks it records for that row."""


def _said_elsewhere(view: ArtifactView, spec: str, own: str) -> list[_Said]:
    """Every version ever pushed of every fragment outside *own*'s feature root that defines or
    amends a row citing *spec*: the fold reads a feature as it merged, and its tip may say
    otherwise. One that is no YAML says whatever its text names."""
    from fr.acceptance.fragment import fragment_slug_for_spec
    from fr.acceptance.ledger_fold import cited_spec
    from fr.acceptance.model import AcceptanceError
    from fr.acceptance.walks import fragment_walks
    from fr.placement.view import PlacementView
    from fr.settings import SettingsError

    tip, top = view.tip(), f"{view.prefix}/"
    if (tip, top) not in _VERSIONS:
        _VERSIONS.clear()
        _VERSIONS[tip, top] = view.fragment_versions()
    versions = _VERSIONS[tip, top]
    slug = fragment_slug_for_spec(spec)
    slugs = {slug}
    with contextlib.suppress(SettingsError):
        if isinstance(view, PlacementView):
            slugs |= view.layout().known_as("spec", slug)
    citing = {
        rid
        for v in versions
        if any(s in v.text for s in slugs)
        for rid, origins in (_rows_and_amended(v.text) or ({}, ()))[0].items()
        if any(cited_spec(o) in slugs for o in origins)
    }
    said: list[_Said] = []
    for v in versions:
        path, text = v.path, v.text
        named = {rid for rid in citing if rid in text}
        if (v.feature == own and not v.after_merge) or not (named or any(s in text for s in slugs)):
            continue
        read = _rows_and_amended(text)
        if read is not None:
            if not citing & {*read[0], *read[1]}:
                continue
            named = citing & set(read[1])
        walks: Mapping[str, Collection[Walk]] = {}
        with contextlib.suppress(AcceptanceError):  # no walk of it counts then
            walks = fragment_walks([(path, text)])
        said.append(_Said(v.feature, v.after_merge, frozenset(named), walks))
    return said


def _rows_and_amended(text: str) -> tuple[dict[str, list[str]], list[str]] | None:
    """(row id -> origins, the rows amended) as the YAML of a fragment says, whether or not it
    is a valid one; None when it is no such YAML."""
    try:
        doc = yaml.safe_load(text)
        return (
            {str(r["id"]): [str(o) for o in r.get("origin") or ()] for r in doc.get("rows") or ()},
            [str(a["row"]) for a in doc.get("amendments") or ()],
        )
    except yaml.YAMLError, AttributeError, KeyError, TypeError:
        return None


def _append_after_merge(
    view: ArtifactView, fid: str | None, scope: str, slug: str, root: Path
) -> None:
    """Append the *scope* journal of feature *fid*'s `after-merge/` directory, at the tip, to the
    copy's own journal *slug*: the Test Plan outcomes (spec) and the ops' evidence (plan,
    review l-tests-r13) recorded after the merge, the last entry being the one that counts."""
    from fr.journal.model import journal_kinds, journal_read_rels

    rels = journal_read_rels(scope, slug)  # type: ignore[arg-type]
    kind = journal_kinds(scope)[0]
    text = next(iter(view.ledger(kind, feature=fid).values()), None) if fid else None
    if text is None:
        return
    path = next((root / r for r in rels if (root / r).is_file()), root / rels[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(f"\n{text}")


def gated_rows_at(
    checkout: Checkout,
    ref: str,
    branch: str,
    *,
    texts: Cursors | None = None,
    blockers: bool = False,
    offline: bool = False,
    baseline: Baseline | None = None,
) -> LedgerRead:
    """The ledger read for the run on *branch* at *ref* (the default branch's tip). No cursor naming
    the branch (a debug batch, a run that left none) is no row and no run gate: such a gate passes
    only explicitly. An exit that cannot be read raises `TriageError`. *texts*: a
    `read_cursors(checkout, ref)` read that a landing's run is taken from (`_baseline_run`).
    *blockers* adds, per post-merge gate instance of the exit, what `fr.ops.holds.gate_blockers`
    says holds it (R1), from the same copy and the same exit. A row reads walked with a walk that
    waits only for its own gate's passed label, as that gate's own check reads it
    (`fr.ops.holds.gated_rows`). *offline*: ask no forge for a label.

    *baseline*: the commit the merged PR landed with (spec 2026-12-batch-landing-evidence R1,
    R2). Under quiet and stealth the cursor, spec, plan, journals and rows are read there, as
    the feature that owned the branch then held them, and what was recorded after the merge
    (its `after-merge/`, what other features say of its rows) at the tip, for that same
    feature. Under `repo` the read is at *ref*, as without one. The cursor read is the run
    the baseline names, and one absent there is a `TriageError`. What the baseline's commit
    holds already counts for nothing (R7, `landed_evidence`): each row is walked only by a walk
    recorded after it, whatever its status says, and the blockers leave out its walks, its
    Test Plan outcomes but those still owed there, and its op evidence."""
    from fr.acceptance.model import AcceptanceError, archive_twin
    from fr.archive import spec_slug_of
    from fr.placement.view import PlacementView
    from fr.requirements import run_spec
    from fr.run.model import RunStateError, parse_run_state
    from fr.settings import SettingsError
    from fr.verification.exit import run_exit
    from fr.verification.rows import spec_section_at
    from fr.verification.spec_section import SectionError

    view = view_of(checkout)
    at: ArtifactView = view
    own: str | None
    pin: str | None = None
    landed: str | None = None
    if baseline is None:
        with triage_errors():
            own = _feature(view, branch)
        found = _run_text(checkout, ref, branch, view)
    else:
        at, own, pin = _landed_feature(view, baseline)
        landed = baseline.commit
        found = _baseline_run(checkout, ref, branch, baseline, texts, at)
    if found is None:
        return NO_RUN
    run, text = found
    tip = view.of_feature(own) if isinstance(view, PlacementView) and own else view
    at_landing = landed if view.placement != paths.REPO else None  # else the run is the tip's
    try:
        with _landing_reads(run, at_landing):  # the cursor, as the landing holds it
            state = parse_run_state(text)
            spec = run_spec(state)
            if spec:
                _within(spec, ("spec", "spec-archived"), "spec")
            twin = archive_twin(spec) if spec else None
            plans = _plan_paths(state)
        artifacts = (*ARTIFACT_INPUTS, *(p for p in (spec, twin) if p), *plans)
        evidence = None
        if baseline is not None:
            evidence = landed_evidence(
                checkout, view, baseline, branch=branch, spec=spec,
                plan=plans[0] if plans else None,
            )  # fmt: skip
        if blockers:
            artifacts += _journal_paths(state, spec)
        runbook = _runbook_paths(checkout, ref) if blockers else ()
        with tempfile.TemporaryDirectory(prefix="fr-ledger-") as tmp:
            root = Path(tmp) / "tree"
            with _landing_reads(run, at_landing):  # its spec, plan, fragments and journals
                with triage_errors():
                    at.snapshot(artifacts, root, branch=branch, commit=commit_for(at, ref, landed))
                spec_section_at(root, spec)  # read again below, with the configuration
            _configuration(checkout, ref, runbook, root)  # from here on, what tips hold
            recorded = None
            if plans:
                _append_after_merge(tip, own, "plan", Path(plans[0]).name, root)
            if spec:
                _append_after_merge(tip, own, "spec", spec_slug_of(Path(spec)), root)
                recorded = _recorded_rows(
                    checkout, ref, tip, own or "", spec, root, offline=offline, pin=pin
                )  # fmt: skip
            exit_ = run_exit(root, state, rows=recorded)
            section = spec_section_at(root, spec)
            held: dict[str, tuple[str, ...]] = {}
            unknown: dict[str, str] = {}
            if blockers:
                held, unknown = _blockers(root, state, exit_, evidence)
    except (
        RunStateError,
        SectionError,
        AcceptanceError,
        SettingsError,
        OSError,
        ValueError,
    ) as exc:
        raise TriageError(f"the exit of run {run} cannot be read: {exc}") from exc
    if exit_.remap_problem:
        raise TriageError(f"the gate remap is unreadable: {exit_.remap_problem}")
    lines = section.row_gates if section is not None else {}
    inherited = any(
        exit_.row_kinds[r.id] == exit_.run_kind
        and r.id not in lines
        and exit_.row_gates[r.id] == exit_.run_gate
        for r in exit_.rows
    )
    rows = tuple(
        _gated_row(r, exit_.row_gates[r.id], evidence)
        for r in (exit_.awaiting.get(g.id, g) for g in exit_.gated_rows)
    )
    return LedgerRead(
        rows,
        exit_.run_gate,
        inherited,
        exit_.ops_promoted,
        promoted=exit_.promoted,
        promotion_unknown=exit_.promotion_unknown,
        run=run,
        envs=exit_.envs,
        blockers=held,
        blockers_unknown=unknown,
    )


def _landed_feature(
    view: ArtifactView, baseline: Baseline
) -> tuple[ArtifactView, str | None, str | None]:
    """`(view, feature, pin)` of a read at *baseline*: the view that reads the feature that
    landed, that feature's id at the tip, and the clean commit the fold pins it at. Under `repo`,
    the view itself and no feature or pin. A feature with another id at the tip is a
    `LandingReadError`."""
    from fr.placement.view import PlacementView

    if not isinstance(view, PlacementView) or not baseline.feature:
        return view, None, None
    try:
        with triage_errors():
            own = view.feature_at_tip(baseline.feature, baseline.commit)
            pin = view.clean_commit(baseline.commit)
    except TriageError as exc:
        raise LandingReadError(str(exc)) from exc
    if own != baseline.feature:
        raise LandingReadError(
            f"the feature {baseline.feature} of {baseline.commit[:12]} is {own} at the tip: its "
            "rows cannot be read as they landed"
        )
    return view.of_feature(own), own, pin


def _gated_row(row: Row, gate: str, evidence: Evidence | None) -> GatedRow:
    """*row* as the gate reads it; with *evidence*, walked only when it reads walked as it
    stands AND by a walk recorded after the landing (whichever row a walk there was on: a row
    may have another id since), and `left_out` when it reads walked as it stands but not so.
    A row with no walk the landing held reads as it stands (review p2-r8)."""
    walked = row_walked(row)
    if evidence is None or evidence.every_walk.isdisjoint(row.walks):
        return GatedRow(row.id, gate, walked, tuple(row.issues))  # nothing to leave out
    after = walked and row_walked(row, evidence.every_walk)
    return GatedRow(row.id, gate, after, tuple(row.issues), left_out=walked and not after)


def _journal_paths(state: RunState, spec: str | None) -> tuple[str, ...]:
    """The spec journal and the plan journal of the run, live and archived: what the Test Plan
    outcomes and the ops' evidence are recorded in. Built from the relative path constants,
    like `EXIT_INPUTS`, so the driver's own working directory decides nothing."""
    from fr.archive import spec_slug_of

    out: list[str] = []
    if spec:
        slug = spec_slug_of(Path(spec))
        out += [repo_rel(k, slug) for k in ("journal-specs", "journal-archived-specs")]
    plan = next((p for p in _plan_paths(state)[:1]), None)
    if plan:
        slug = Path(plan).name
        out += [repo_rel(k, slug) for k in ("journal-plans", "journal-archived-plans")]
    return tuple(out)


def _runbook_paths(checkout: Checkout, ref: str) -> tuple[str, ...]:
    """The runbook file `.fr/ops.yaml` names at *ref* (relative to the repo root), which a plan
    op may `needs:`; none when there is no such config or it does not say."""
    from fr.config.space import config_space
    from fr.ops.load import CONFIG_REL

    with triage_errors():
        space = config_space(checkout.path)
        text = (
            space.at_default(CONFIG_REL.as_posix())
            if space.ref is not None
            else checkout.show(ref, CONFIG_REL.as_posix())
        )
    if text is None:
        return ()
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        return ()  # `load_ops` says so, as `fr gate pass` would
    runbook = doc.get("runbook") if isinstance(doc, dict) else None
    return (runbook,) if isinstance(runbook, str) and runbook else ()


def _blockers(
    root: Path, state: RunState, exit_: Exit, evidence: Evidence | None
) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
    """Per post-merge gate instance of *exit_*, `gate_blockers` over the copy *root* (the check
    `fr gate pass --run` makes, R1), with what *evidence* holds left out; an instance whose
    check cannot be made is in the second map with the reason, and never stops another's."""
    from fr.acceptance.model import AcceptanceError
    from fr.gates import POST_MERGE_GATES, gate_of
    from fr.ops.holds import gate_blockers
    from fr.ops.load import OpsLoadError
    from fr.ops.testplan import TestPlanInstanceError
    from fr.settings import SettingsError
    from fr.spec import TestPlanHeadingError
    from fr.verification.spec_section import SectionError

    held: dict[str, tuple[str, ...]] = {}
    unknown: dict[str, str] = {}
    for instance in sorted(i for i in exit_.gates if gate_of(i) in POST_MERGE_GATES):
        try:
            held[instance] = tuple(
                gate_blockers(root, state, instance, exit_=exit_)
                if evidence is None
                else _landed_blockers(root, state, instance, exit_, evidence)
            )
        except (
            OpsLoadError,
            TestPlanHeadingError,
            TestPlanInstanceError,
            SectionError,
            AcceptanceError,
            SettingsError,
            OSError,
        ) as exc:
            unknown[instance] = str(exc).replace(f"{root}/", "").replace(str(root), ".")
    return held, unknown


def _landed_blockers(
    root: Path, state: RunState, instance: str, exit_: Exit, evidence: Evidence
) -> list[str]:
    """`gate_blockers` with what *evidence* holds left out, every walk there from every row
    (review p2-r3), and an item open only because of that said so: a step whose outcome, or an
    op whose evidence, was recorded only before the PR merged (review p2-r4)."""
    from fr.ops.holds import EXCLUDED_OP, NO_OUTCOME, gate_items

    evidence = evidence.judged(_test_plan(root, state))
    every = evidence.every_walk
    items = gate_items(
        root, state, instance, exit_=exit_,
        exclude_walks={r.id: every for r in exit_.gated_rows},
        exclude_outcomes=evidence.outcomes, exclude_op_entries=evidence.op_entries_of,
    )  # fmt: skip
    lines: list[str] = []
    for item in items:
        if item.discharged:
            continue
        unrecorded = item.why == f"{NO_OUTCOME} — {item.text}"
        if unrecorded and item.step in evidence.steps:
            lines.append(f"{item.what}: its outcome was recorded only before the PR merged, "
                         f"which counts for nothing — {item.text}")  # fmt: skip
        elif item.why == EXCLUDED_OP:
            lines.append(f"{item.what}: closed only by evidence recorded before the PR merged, "
                         "which counts for nothing")  # fmt: skip
        else:
            lines.append(item.line)
    return lines


def _test_plan(root: Path, state: RunState) -> dict[int, Step]:
    """Step number -> each step of the Test Plan of the run's spec in the copy *root*: the steps
    judged now. Empty when the spec or its Test Plan is not there: the gate's own check says
    so."""
    from fr.acceptance.model import archive_twin
    from fr.requirements import run_spec
    from fr.spec import TestPlanHeadingError, test_plan_steps

    spec = run_spec(state)
    found = next((root / s for s in (spec, archive_twin(spec) if spec else None)
                  if s and (root / s).is_file()), None)  # fmt: skip
    try:
        return {s.n: s for s in test_plan_steps(found.read_text())} if found else {}
    except TestPlanHeadingError:
        return {}


def _ledger_owed(view: ArtifactView, branch: str) -> tuple[tuple[str, str], ...]:
    """(gate, tracker) for each gate whose LATEST pass in *branch*'s feature's
    `after-merge/gate-passes.yaml` says its walks are owed. An unreadable or invalid
    record is a `TriageError`: never read as "every walk ran"."""
    from fr.verification.gate_passes import FILE_NAME, parse

    if view.placement == "repo":
        return ()
    with triage_errors():
        fid = _feature(view, branch)
        text = view.ledger_file(FILE_NAME, feature=fid) if fid else None
    if text is None:
        return ()
    try:
        passes = parse(text).passes
    except ValueError as exc:
        raise TriageError(f"{branch}'s {FILE_NAME} cannot be read: {exc}") from exc
    latest = {p.gate: p for p in passes}
    return tuple((g, p.tracker) for g, p in latest.items() if p.walks == "owed" and p.tracker)


def _feature(view: ArtifactView, branch: str) -> str | None:
    """*branch*'s feature at the view's ref; None under `repo`, and when it has none."""
    from fr.placement.view import PlacementView

    return view.layout().feature_of_branch(branch) if isinstance(view, PlacementView) else None
