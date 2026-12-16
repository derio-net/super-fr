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
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from fr.acceptance.walks import latest_walk, row_walked
from fr.artifacts.layout import file_rel, repo_rel
from fr.artifacts.paths import KIND_DIRS, LEGACY_CONFIG
from fr.artifacts.view import ArtifactView, FileProblem, FragmentVersion
from fr.config.space import SPACE_DIR
from fr.triage.batch_drive import find_run
from fr.triage.batch_drive_types import GatedRow
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.runview import commit_for, triage_errors, view_of

if TYPE_CHECKING:
    from fr.acceptance.fold import Effective
    from fr.acceptance.model import Row, Walk
    from fr.placement.merged import MergedPr
    from fr.run.model import RunState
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
    """`devops` holds because the run's plan has ops (fr-ops R13): its pass is `fr gate
    pass`'s, which folds the op evidence, never the walked rows'."""
    promoted: frozenset[str] = frozenset()
    """The devops instances the plan's ops promote (R2a): walked rows never pass these."""
    promotion_unknown: bool = False
    """The plan's ops could not be read: walked rows pass no devops instance (l-errors-r4)."""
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
    checkout: Checkout, ref: str, *, branch: str | None = None, view: ArtifactView | None = None
) -> Cursors:
    """Every live and archived run cursor at *ref* (gh#1399: the close-out archives a run
    before its post-merge gate passes, and the rows it gates still owe). A caller reading
    many branches at one ref reads them once (spec 2026-11-28-tester-gate-auto-pass); one
    reading a single branch names it, and only that feature's cursors are read.

    A cursor's `run` in the parsed document is its checked id (`fr.run.cursors.checked_run_id`,
    #2052): its own field where the layout files that id at the cursor's path, else the name the
    layout serves it by. A cursor that names another run (two features of one branch, #2045) is
    never read as that run, so no reader dedupes it into one."""
    texts: Cursors = []
    view = view_of(checkout, view)
    commit = commit_for(view, ref)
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
                holders = [f.id for f in view.features(commit=commit) if f.branch == branch]
                owners = dict.fromkeys(found, holders[0] if len(holders) == 1 else None)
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
                _check_run(view, owners.get(name), name, doc, commit)
                texts.append((text, doc))
    return texts


def _check_run(
    view: ArtifactView, fid: str | None, name: str, doc: dict[str, object], commit: str | None
) -> None:
    """Replace *doc*'s `run` with the checked id of the cursor *view* serves as *name* in the
    feature *fid* (None: not known, so only its served name counts)."""
    from fr.run.cursors import checked_run_id

    field = doc.get("run")
    if not isinstance(field, str) or "/" in name:
        return
    served = name.removesuffix(".yaml")
    doc["run"] = checked_run_id(
        served,
        field,
        lambda f: (
            f == served if fid is None else view.names_run(served, f, feature=fid, commit=commit)
        ),
    )


def _run_text(
    checkout: Checkout,
    ref: str,
    branch: str,
    *,
    pr: int | None = None,
    repo: str | None = None,
    texts: Cursors | None = None,
) -> tuple[str, str] | None:
    """`(run id, cursor text)` of the cursor at *ref* naming *branch*; None when none does.
    *texts*: `read_cursors(checkout, ref)`, when the caller already holds it.

    With *pr* (a merged PR outside a batch, spec 2026-11-28-tester-gate-auto-pass R5) the
    cursor must be the ONE run naming the branch (a run's live and archived copies are one),
    and its recorded `pr`, when it has one, must be this PR's url (`/<repo>/pull/<pr>`, *repo*
    when given): more than one run, or a cursor recording another PR (or a `pr` that is not
    a url), raises `TriageError`, so the read is reported and nothing is planned from it."""
    if texts is None:
        texts = read_cursors(checkout, ref, branch=branch)
    if pr is not None:
        named = list({
            str(doc.get("run")): (str(doc.get("run")), text, doc)
            for text, doc in texts
            if isinstance(doc, dict) and doc.get("branch") == branch and doc.get("run")
        }.values())  # fmt: skip
        if len(named) > 1:
            runs = ", ".join(sorted(r for r, _, _ in named))
            raise TriageError(f"more than one run cursor names branch {branch}: {runs}")
        if not named:
            return None
        run, text, doc = named[0]
        recorded = doc.get("pr")
        want = f"/{repo}/pull/{pr}" if repo else f"/{pr}"
        if recorded is not None and not (
            isinstance(recorded, str) and recorded.rstrip("/").lower().endswith(want.lower())
        ):
            raise TriageError(
                f"the run cursor {run} on branch {branch} records PR {recorded!r}, "
                f"not {repo or ''}#{pr}"
            )
        return run, text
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


def _snapshot(
    checkout: Checkout,
    ref: str,
    view: ArtifactView,
    branch: str,
    artifacts: tuple[str, ...],
    runbook: tuple[str, ...],
    root: Path,
) -> None:
    """One directory laid out as under `repo`: the run's *artifacts* from the view, the
    repo's configuration from where its placement keeps it (the product *ref* under `repo`,
    the configuration branch's tip under quiet and stealth, review p2-r1), and the *runbook*
    files from the product *ref*; the snapshot's own git repository is made last, so it holds
    all of them. A view or space that cannot be read is a `TriageError`."""
    from fr.config.space import config_space

    with triage_errors():
        view.snapshot(artifacts, root, branch=branch, commit=commit_for(view, ref))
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
    branch: str,
    spec: str,
    root: Path,
    *,
    offline: bool,
) -> Effective | None:
    """The copy *root*'s own rows with what was recorded elsewhere about the rows citing
    *spec*, or None when no ledger and no other feature ever named one: the copy then says
    all there is.

    The fold of the other features, as PUSHED (a local placement worktree may be behind the
    fetched ref), only ever ADDS to the copy (operator decision, #2005): it brings the rows of
    other roots, and re-judges a row of the copy only by what a ledger or another merged
    feature said of that very row (`_rejudged`). So a fold that misses something, such as a
    feature git finds no merge of, can hide no row. What is said of a row the fold does not
    know cannot be judged: that row is unwalked."""
    from fr.acceptance.fold import effective, fold_of_space
    from fr.placement.merged import merged_features
    from fr.placement.view import PlacementView

    if not isinstance(view, PlacementView):
        return None
    own = _feature(view, branch) or ""
    said = _said_elsewhere(view, spec, own)
    others = frozenset(s.feature for s in said)
    if not others:
        return None
    tips = (str(checkout.path), checkout.rev_parse(ref), view.tip())
    key = (*tips, own, others, offline)
    if key not in _FOLDS:
        for old in [k for k in _FOLDS if k[:3] != tips]:
            del _FOLDS[old]
        layout = view.on_disk()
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


def _append_outcomes(view: ArtifactView, branch: str, spec: str, root: Path) -> None:
    """Append the spec journal of *branch*'s `after-merge/` directory to the copy's own: the Test
    Plan outcomes recorded after the merge, the last entry of a step being the one that counts."""
    from fr.archive import spec_slug_of
    from fr.journal.model import journal_read_rels

    rels = journal_read_rels("spec", spec_slug_of(Path(spec)))
    fid = _feature(view, branch)
    text = next(iter(view.ledger("journal-specs", feature=fid).values()), None) if fid else None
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
    pr: int | None = None,
    repo: str | None = None,
    texts: Cursors | None = None,
    blockers: bool = False,
    offline: bool = False,
) -> LedgerRead:
    """The ledger read for the run on *branch* at *ref* (the default branch's tip). No
    cursor naming the branch (a debug batch, a run that left none) is no row and no run
    gate: such a gate passes only explicitly. An exit that cannot be read raises
    `TriageError`. *pr* narrows the read to the cursor of that merged PR, and *texts* reuses
    a `read_cursors` read (`_run_text`). *blockers* adds, per post-merge gate instance of the
    exit, what `fr.ops.holds.gate_blockers` says holds it (R1), from the same copy and the
    same exit. A row reads walked with a walk that waits only for its own gate's passed label,
    as that gate's own check reads it (`fr.ops.holds.gated_rows`). *offline*: ask no forge for
    a label."""
    from fr.acceptance.model import AcceptanceError, archive_twin
    from fr.requirements import run_spec
    from fr.run.model import RunStateError, parse_run_state
    from fr.settings import SettingsError
    from fr.verification.exit import run_exit
    from fr.verification.rows import spec_section_at
    from fr.verification.spec_section import SectionError

    found = _run_text(checkout, ref, branch, pr=pr, repo=repo, texts=texts)
    if found is None:
        return NO_RUN
    run, text = found
    view = view_of(checkout)
    try:
        state = parse_run_state(text)
        spec = run_spec(state)
        if spec:
            _within(spec, ("spec", "spec-archived"), "spec")
        twin = archive_twin(spec) if spec else None
        artifacts = (*ARTIFACT_INPUTS, *(p for p in (spec, twin) if p), *_plan_paths(state))
        if blockers:
            artifacts += _journal_paths(state, spec)
        runbook = _runbook_paths(checkout, ref) if blockers else ()
        with tempfile.TemporaryDirectory(prefix="fr-ledger-") as tmp:
            root = Path(tmp) / "tree"
            _snapshot(checkout, ref, view, branch, artifacts, runbook, root)
            recorded = None
            if spec:
                _append_outcomes(view, branch, spec, root)
                recorded = _recorded_rows(checkout, ref, view, branch, spec, root, offline=offline)
            exit_ = run_exit(root, state, rows=recorded)
            section = spec_section_at(root, spec)
            held: dict[str, tuple[str, ...]] = {}
            unknown: dict[str, str] = {}
            if blockers:
                held, unknown = _blockers(root, state, exit_)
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
        GatedRow(r.id, exit_.row_gates[r.id], row_walked(r), tuple(r.issues))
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
    root: Path, state: RunState, exit_: Exit
) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
    """Per post-merge gate instance of *exit_*, `gate_blockers` over the copy *root* (the check
    `fr gate pass --run` makes, R1); an instance whose check cannot be made is in the second
    map with the reason, and never stops another's."""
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
            held[instance] = tuple(gate_blockers(root, state, instance, exit_=exit_))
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


@dataclass(frozen=True)
class CloseoutRead:
    """What the collected close-out needs of one batch's run on the default branch (R15):
    the run id (None: no cursor names the branch, a debug batch), the Test Plan steps with
    no recorded outcome, the gated rows, and the issues (`owner/repo#n`) a narrowing
    decision of the run's spec or plan journal names, which the close-out never closes."""

    run: str | None
    missing: tuple[int, ...] = ()
    rows: tuple[GatedRow, ...] = ()
    narrowed: tuple[str, ...] = ()
    step_gates: tuple[tuple[int, str], ...] = ()
    """Each missing step's gate tag, from the Test Plan (spec 2026-12-03 R7); an untagged
    step is absent (its effective gate is the run's)."""
    feature: str | None = None
    """The run's spec slug: the feature a link amendment names (R7)."""
    owed: tuple[tuple[str, str], ...] = ()
    """The gates whose latest pass the feature's records from after the merge say is owed, each
    with its tracker (`gate-passes.yaml`, R7; review p4-r9): the record a pass leaves under
    `forge.comments: off`. Empty under `repo`."""


def closeout_read(checkout: Checkout, ref: str, branch: str, repo: str) -> CloseoutRead:
    """`CloseoutRead` for the run on *branch* at *ref*, from a copy of only what it needs
    (as `gated_rows_at`). An unreadable run raises `TriageError`."""
    from fr.archive import missing_outcomes, spec_slug_of
    from fr.journal.model import JournalParseError, parse_journal, resolve_journal_read_path
    from fr.record.pr_body import normalize_issue_ref
    from fr.requirements import run_spec
    from fr.run.model import RunStateError, parse_run_state
    from fr.spec import TestPlanHeadingError

    found = _run_text(checkout, ref, branch)
    if found is None:
        return CloseoutRead(None)
    run, text = found
    rows = gated_rows_at(checkout, ref, branch).rows
    owner, _, name = repo.partition("/")
    view = view_of(checkout)
    try:
        state = parse_run_state(text)
        spec = run_spec(state)
        plan = next(
            (r.emitted["plan"] for r in state.steps.values() if r.emitted and "plan" in r.emitted),
            None,
        )
        with tempfile.TemporaryDirectory(prefix="fr-closeout-") as tmp:
            root = Path(tmp) / "tree"
            paths = (KIND_DIRS["journal"], *(p for p in (spec,) if p))
            with triage_errors():
                view.snapshot(paths, root, branch=branch, commit=commit_for(view, ref))
            missing: tuple[int, ...] = ()
            tags: tuple[tuple[int, str], ...] = ()
            feature = spec_slug_of(Path(spec)) if spec else None
            journals: list[Path] = []
            if spec and (root / spec).is_file():
                owed = missing_outcomes(root, root / spec)
                missing = tuple(s.n for s in owed)
                tags = tuple((s.n, s.gate) for s in owed if s.gate is not None)
                journals.append(resolve_journal_read_path(root, "spec", spec_slug_of(root / spec)))
            if plan:
                journals.append(resolve_journal_read_path(root, "plan", Path(plan).name))
            narrowed: list[str] = []
            for journal in journals:
                if not journal.is_file():
                    continue
                for e in parse_journal(journal.read_text(encoding="utf-8")):
                    if e.kind == "decision":
                        narrowed += [
                            n for ref_ in e.narrows
                            if (n := normalize_issue_ref(ref_, (owner, name))) is not None
                        ]  # fmt: skip
    except (RunStateError, JournalParseError, OSError, ValueError, TestPlanHeadingError) as exc:
        raise TriageError(f"run {run} cannot be read for its close-out: {exc}") from exc
    owed_walks = _ledger_owed(view, branch)
    return CloseoutRead(
        run, missing, rows, tuple(dict.fromkeys(narrowed)), tags, feature, owed_walks
    )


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
