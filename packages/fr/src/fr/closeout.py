"""Pure classification of branch-changed paths into live artifacts (§A,
2026-09-28-closeout-always spec), plus `owed_artifacts` (§C) — the ONE
definition of "live, but its PR already merged" that `fr status` and
`fr archive --all` both iterate.

`branch_artifacts` makes no git calls: it only reads `changed` (repo-relative
paths, e.g. from `fr.isolation.landing.branch_changed_paths`) against the
working tree, so it needs no git repo to be unit-tested. `owed_artifacts`
does read the working tree and `evidence` (a `MergeEvidence` the CALLER
already fetched) but makes no forge call and mutates nothing.

Path-root constants are reused from each kind's own module rather than
re-declared here (`fr.archive.PLANS_REL`, `fr.journal.model.JOURNALS_REL` +
its scope→dir map, `fr.run.model.RUNS_REL`, `fr.usage.file.USAGE_REL`) —
one source of truth per layout, per AGENTS.md's artifact-versioning rule.
"""

from __future__ import annotations

import functools
import shlex
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Literal, Protocol

from fr.archive import PLANS_REL
from fr.artifacts.layout import (
    file_rel,
    first_name,
    layout_at,
    layout_for,
    layout_of,
    layout_over,
    repo_rel,
)
from fr.artifacts.paths import KIND_DIRS, REPO
from fr.gates import POST_MERGE_OPS_GATE as OPS
from fr.journal.model import JOURNALS_REL, SCOPE_DIRS
from fr.run.model import RUNS_REL
from fr.settings import SettingsError
from fr.usage.file import USAGE_REL

if TYPE_CHECKING:
    from fr.archive import MergeEvidence
    from fr.archive_followups import Filed, OpenEnd
    from fr.artifacts.layout import Layout
    from fr.artifacts.paths import ArtifactSpace
    from fr.artifacts.view import ArtifactView
    from fr.ghclient import GhClient
    from fr.journal.model import JournalEntry
    from fr.parser import Plan
    from fr.placement.merged import MergedFeature, MergedPr
    from fr.run.model import RunState

ArtifactKind = Literal["plan", "spec", "journal", "run", "usage"]

SPECS_REL = Path(repo_rel("spec"))
IMPLEMENTED_PLANS_REL = Path(repo_rel("plan-archived"))
IMPLEMENTED_SPECS_REL = Path(repo_rel("spec-archived"))
EPIC_RELS = (Path(repo_rel("epic")), Path(repo_rel("epic-archived")))
"""No archive moves an epic (spec 2026-12-09-epics-off-repo R10): only `fr epic close` does."""

# dir name (e.g. "specs") -> journal scope (e.g. "spec")
_JOURNAL_SCOPE_BY_DIR: dict[str, str] = {dirname: scope for scope, dirname in SCOPE_DIRS.items()}


@dataclass(frozen=True)
class BranchArtifact:
    """One live artifact a branch touched.

    `owner` is the plan dir name for a `plan` artifact, the journal scope
    (`spec`/`plan`/`debug`) for a `journal` artifact, and `None` for a
    `spec`, `run` or `usage` artifact — later phases (§B/§C) derive a
    run/usage's owning plan from the cursor's own `emitted.plan`, not from
    its path.
    """

    kind: ArtifactKind
    path: Path  # repo-relative, live location
    owner: str | None


def _under(parts: tuple[str, ...], rel: Path) -> bool:
    rel_parts = rel.parts
    return parts[: len(rel_parts)] == rel_parts


def journal_scope_and_slug(path: Path) -> tuple[str, str] | None:
    """`(scope, slug)` for a live journal path
    (`docs/fr/journals/<scope-dir>/<slug>.md`), or `None` when
    `path` doesn't have that shape. The one classifier `branch_artifacts` and
    `owed_artifacts` both use, so a journal's scope is derived in exactly one
    place (2026-09-28-closeout-always §C)."""
    parts = path.parts
    journals_parts = JOURNALS_REL.parts
    if _under(parts, JOURNALS_REL) and len(parts) == len(journals_parts) + 2:
        scope_dir = parts[len(journals_parts)]
        scope = _JOURNAL_SCOPE_BY_DIR.get(scope_dir)
        if scope is not None and path.suffix == ".md":
            return scope, path.stem
    return None


def branch_artifacts(repo_root: Path, changed: Iterable[str]) -> list[BranchArtifact]:
    """Classify `changed` (repo-relative paths) into live artifacts.

    A path no longer present in the working tree is a deletion and drops
    out (d2: added and modified are archived alike, but there is nothing
    live left to archive for a deletion). Every file under one plan dir
    collapses into a single `plan` artifact. `<run-id>.records/` (a
    step-record dir, transient by design) is never an artifact. Neither is an epic nor
    an epic's journal (spec 2026-12-09-epics-off-repo R10, #1957): an epic outlives every
    feature that touches it, and only `fr epic close` changes its state.
    """
    plans: dict[str, Path] = {}
    artifacts: list[BranchArtifact] = []
    plans_parts = PLANS_REL.parts
    specs_parts = SPECS_REL.parts
    runs_parts = RUNS_REL.parts
    usage_parts = USAGE_REL.parts

    for rel in changed:
        if not (repo_root / rel).exists():
            continue  # deleted
        path = Path(rel)
        parts = path.parts
        if any(_under(parts, epics) for epics in EPIC_RELS):
            continue

        if _under(parts, PLANS_REL) and len(parts) > len(plans_parts) + 1:
            slug = parts[len(plans_parts)]
            plans.setdefault(slug, Path(*parts[: len(plans_parts) + 1]))
            continue

        if _under(parts, SPECS_REL) and len(parts) == len(specs_parts) + 1 and path.suffix == ".md":
            artifacts.append(BranchArtifact(kind="spec", path=path, owner=None))
            continue

        if _under(parts, JOURNALS_REL):
            scope_slug = journal_scope_and_slug(path)
            if scope_slug is not None and scope_slug[0] != "epic":
                artifacts.append(BranchArtifact(kind="journal", path=path, owner=scope_slug[0]))
            continue

        if _under(parts, RUNS_REL) and len(parts) == len(runs_parts) + 1:
            if path.suffix == ".yaml":
                artifacts.append(BranchArtifact(kind="run", path=path, owner=None))
            continue

        if _under(parts, USAGE_REL) and len(parts) == len(usage_parts) + 1:
            if path.suffix == ".yaml":
                artifacts.append(BranchArtifact(kind="usage", path=path, owner=None))
            continue

    for slug, plan_dir in plans.items():
        artifacts.append(BranchArtifact(kind="plan", path=plan_dir, owner=slug))

    return artifacts


# --- §C: the repo-wide plan sweep's "archivable" bucket, and owed_artifacts -


@dataclass(frozen=True)
class PlanSweep:
    """The four buckets of the repo-wide plan sweep (spec 2026-09-23 §3.B).

    Moved here from `fr.commands.status_cmd` (2026-09-28-closeout-always §C)
    so `fr status` and `owed_artifacts` share exactly one "this plan is
    merged and locally complete, and waiting to be archived" predicate —
    `status_cmd` calls `plan_sweep` and imports this type back. Pure given
    `evidence`: it never fetches, so the caller controls when the network is
    touched (once per invocation, per #544).
    """

    evidence: MergeEvidence
    archivable: list[str]
    """Merged (see `_plan_merged`) and locally complete, manual phases included."""
    merged_manual_open: list[tuple[str, list[int]]]
    """Merged, but these local phase numbers are still open."""
    complete_unmerged: list[str]
    """Locally complete, not merged — or merge state unknown (`ref is None`)."""
    in_progress: list[str]
    """Everything else, a plan the working tree cannot parse included."""
    commands: dict[str, str] = field(default_factory=dict)
    """Plan name -> the command that archives it, when it is not `fr archive <plan dir>`
    (under quiet and stealth: `fr archive --branch <b>`, R25)."""
    branches: dict[str, str] = field(default_factory=dict)
    """Plan name -> the code branch its feature names, under quiet and
    stealth, where no run cursor of another feature is in this checkout's view."""
    merged_commits: dict[str, str] = field(default_factory=dict)
    """Plan name -> the default ref's commit that merged it, when the sweep knows it
    (under quiet and stealth, from `fr.placement.merged`)."""
    plan_dirs: dict[str, Path] = field(default_factory=dict)
    """Plan name -> its directory, where the resolver put it, under quiet and stealth
    (in a feature root of the fr or tracking worktree, never the product checkout)."""
    features: dict[str, str] = field(default_factory=dict)
    """Plan name -> the id of its feature (`<YYYY-MM>-<name>`), under quiet and stealth."""


def _plan_merged(name: str, plan: Plan, evidence: MergeEvidence) -> bool:
    """Every agentic phase of the WORKING-TREE plan is complete on the ref.

    `agentic_landed` alone is judged from the ref's copy of the plan, so a
    phase added on the branch after an earlier merge would not block it; each
    local agentic phase must be in `landed_phases`.
    """
    landed = evidence.landed_phases.get(name, frozenset())
    return name in evidence.agentic_landed and all(
        p.phase.number in landed for p in plan.phases if p.phase.tag == "agentic"
    )


def plan_sweep(
    repo_root: Path, evidence: MergeEvidence, *, layout: Layout | None = None
) -> PlanSweep:
    """Bucket every live plan by `evidence` (already fetched by the caller: this never
    fetches), read where *layout* (default: the checkout's own) holds it."""
    where = layout if layout is not None else layout_for(repo_root)
    if where.placement != REPO:
        read = layout if layout is not None else layout_for(repo_root, read_only=True)
        return _feature_sweep(repo_root, evidence, read)
    from fr.parser import PlanSchemaError, parse
    from fr.render import plan_locally_complete

    sweep = PlanSweep(evidence, [], [], [], [])
    for name, plan_dir in where.held("plan").items():
        try:
            plan = parse(plan_dir)
        except PlanSchemaError:
            sweep.in_progress.append(name)
            continue
        open_phases = [p.phase.number for p in plan.phases if not plan_locally_complete(p)]
        complete = bool(plan.phases) and not open_phases
        if _plan_merged(name, plan, evidence):
            if complete:
                sweep.archivable.append(name)
            else:
                sweep.merged_manual_open.append((name, open_phases))
        elif complete:
            sweep.complete_unmerged.append(name)
        else:
            sweep.in_progress.append(name)
    return sweep


def _feature_sweep(repo_root: Path, evidence: MergeEvidence, layout: Layout) -> PlanSweep:
    """`plan_sweep` under quiet and stealth: every feature's plans, merged when
    their feature is (`fr.placement.merged`, R17's clause), and archived once a `merged:`
    record agrees (R25: archive moves nothing, so the record is what "archived" means)."""
    from fr.artifacts.view import FileProblem, NewerStamp, say_skipped
    from fr.parser import PlanSchemaError, parse
    from fr.placement.merged import merged_features
    from fr.render import plan_locally_complete

    view = merged_features(layout, repo_root)
    sweep = PlanSweep(evidence, [], [], [], [])
    for each in layout.features():
        feature = view.get(each.id)
        if feature is not None and feature.cached:
            continue  # archived: its `merged:` record agrees with the default ref
        branch = each.branch
        for held, plan_dir in layout.held("plan", feature=each.id).items():
            name = first_name(layout, "plan", held)
            if feature is not None and name in (feature.moved_archived or ()):
                continue  # archived before the move: owes nothing (rehearse-cutover)
            sweep.plan_dirs[name] = plan_dir
            sweep.features[name] = each.id
            if branch:
                sweep.branches[name] = branch
            try:
                plan = parse(plan_dir, cross_feature=True, say_unnamed=False)
            except PlanSchemaError as exc:
                if isinstance(exc.__cause__, NewerStamp):
                    say_skipped([FileProblem(each.id, held, str(exc))])
                sweep.in_progress.append(name)
                continue
            open_phases = [p.phase.number for p in plan.phases if not plan_locally_complete(p)]
            complete = bool(plan.phases) and not open_phases
            if feature is not None and feature.moved_archived is not None:
                agentic_open = any(
                    p.phase.tag == "agentic" and not plan_locally_complete(p) for p in plan.phases
                )
                if agentic_open:  # the move vouches for what main held: that never landed
                    sweep.in_progress.append(name)
                    continue
            if feature is None:
                (sweep.complete_unmerged if complete else sweep.in_progress).append(name)
                continue
            sweep.merged_commits[name] = feature.sha
            sweep.commands[name] = archive_branch_command(branch or each.id)
            if complete:
                sweep.archivable.append(name)
            else:
                sweep.merged_manual_open.append((name, open_phases))
    return sweep


def archive_branch_command(branch: str) -> str:
    """`fr archive --branch <branch>`, or with the id of a feature that has no branch: no other
    command closes one out. Shell-quoted: it comes from a
    placement's `feature.yaml` and is printed as a command to paste (lens l-security-r2)."""
    return f"fr archive --branch {shlex.quote(branch)}"


OwedKind = Literal["debug_journal", "plan", "spec", "orphan_journal", "orphan_run"]


@dataclass(frozen=True)
class Owed:
    """One live artifact whose PR has merged, with the command that clears it
    (2026-09-28-closeout-always spec §C table)."""

    kind: OwedKind
    path: Path  # repo-relative, live location (outside `repo`: in the feature's root)
    clear: str  # the `fr archive …` invocation that moves it
    feature: str = ""  # the feature id that owns it, outside `repo`; empty under `repo`


@dataclass(frozen=True)
class HeldSpec:
    """An on-ref spec that is NOT owed, genuinely stuck rather than merely
    still being built — a pending slice or an unresolved cross-repo row
    (`_PENDING_NOTE_MARK` / `_CROSS_REPO_NOTE_MARK`) — visible, never silent
    (R5). A spec only on the current branch, or one whose note just means
    "still active under plans/", is reported by neither `owed` nor `held`."""

    spec: str  # spec file name
    note: str


@dataclass(frozen=True)
class OwedArtifacts:
    owed: tuple[Owed, ...]
    held: tuple[HeldSpec, ...]


def _ref_tree(repo_root: Path, ref: str) -> frozenset[str] | None:
    """Every file path under `docs/fr/` on `ref`, ONE `git ls-tree`
    call reused by every owed/held check below — the bulk-read counterpart of
    `fr.archive._plans_on_ref`'s one-shot materialization (review finding
    #3: no more one `file_on_ref` subprocess per candidate).

    `None` when the ref cannot be read at all. Every check below treats that
    the same way it treats an absent path: NOT on the ref, so nothing is
    reported owed — fail closed, never "assume it landed"."""
    from fr.git import GitUnavailableError, git_answer

    try:
        result = git_answer(
            repo_root,
            "ls-tree",
            "-r",
            "--name-only",
            ref,
            "--",
            layout_over(repo_root, "repo").rel("superpowers"),
        )
    except GitUnavailableError:
        return None
    if result.returncode != 0:
        return None
    return frozenset(line for line in result.stdout.splitlines() if line)


def _dir_on_ref(ref_files: frozenset[str], rel: Path) -> bool:
    """True iff some file on the ref lives under directory `rel` — `ls-tree`
    lists blobs, not directories, so a real (non-empty) archived directory is
    detected by prefix, exactly as `_dir_on_ref`'s caller needs "this
    implemented/plans/<slug> dir is on the ref"."""
    prefix = f"{rel}/"
    return any(f.startswith(prefix) for f in ref_files)


def _owed_debug_journals(repo_root: Path, ref_files: frozenset[str] | None) -> list[Owed]:
    """A debug journal is done (d2/d3) once it is on the default ref — the
    same rule `fr archive --branch` uses for a branch's own debug journal."""
    if ref_files is None:
        return []
    owed: list[Owed] = []
    for p in layout_at(repo_root).held("journal-debug").values():
        rel = p.relative_to(repo_root)
        if str(rel) in ref_files:
            owed.append(Owed(kind="debug_journal", path=rel, clear="fr archive --all"))
    return owed


def _owed_plans(repo_root: Path, evidence: MergeEvidence) -> list[Owed]:
    sweep = plan_sweep(repo_root, evidence)
    return [
        Owed(
            kind="plan",
            path=sweep.plan_dirs.get(name, Path(repo_rel("plan", name))),
            clear=sweep.commands.get(name, f"fr archive {repo_rel('plan', name)}"),
        )
        for name in sweep.archivable
    ]


# The two note shapes that mean "genuinely stuck", not merely "still being
# built" — the ONLY notes that make a spec `held` (review finding #1). Every
# other note (most commonly "row … still active under plans/") is silent:
# the plan it names is already visible in `fr status`'s plan blocks, so
# repeating it here would just be noise, and — before this fix — was actively
# wrong for a spec that had not even merged yet (see the ref gate below).
_PENDING_NOTE_MARK = "pending — slice not yet built"
_CROSS_REPO_NOTE_MARK = "unresolved locally (cross-repo?)"


def _spec_rows_on_ref(spec_path: Path, repo_root: Path, ref_files: frozenset[str]) -> bool:
    """True iff every Implementation Plans row's local resolution — already
    confirmed to be an archived (`implemented/plans/` or legacy
    `archived-plans/`) directory by `_spec_fully_implemented` — is ALSO on
    the default ref. An `implemented/plans/` dir a branch-only
    `fr archive --force` created locally must not make the spec's completion
    count as landed (review finding #2)."""
    from fr.spec import _resolve_local_plan_dir, parse_spec

    meta = parse_spec(spec_path)
    for row in meta.plans:
        if not row.file or row.file in ("—", "-"):
            continue  # manual/informational row
        resolved = _resolve_local_plan_dir(row, repo_root)
        if resolved is None:
            continue  # cross-repo, resolved via gh elsewhere — nothing local to gate
        try:
            rel = resolved.relative_to(repo_root)
        except ValueError:
            continue
        if not _dir_on_ref(ref_files, rel):
            return False
    return True


def _owed_specs(
    repo_root: Path, ref_files: frozenset[str] | None
) -> tuple[list[Owed], list[HeldSpec]]:
    """`_spec_fully_implemented` with `gh=None` (no forge call, per §C).

    A spec is owed or held ONLY when the spec file itself is already on the
    default ref — its introducing PR has merged. A spec that exists only on
    THIS branch is neither: there is nothing to close out yet, so reporting
    it (as `held`, before this fix) was simply wrong (review finding #1).
    `held` is narrower still: only `_PENDING_NOTE_MARK` /
    `_CROSS_REPO_NOTE_MARK` — an ordinary "still active under plans/" note is
    silent, because the still-active plan is already reported elsewhere.
    """
    from fr.migrate import _spec_fully_implemented

    owed: list[Owed] = []
    held: list[HeldSpec] = []
    if ref_files is None:
        return owed, held
    for spec_path in layout_at(repo_root).held("spec").values():
        rel = spec_path.relative_to(repo_root)
        if str(rel) not in ref_files:
            continue  # only on this branch — its PR has not merged yet
        implemented, note = _spec_fully_implemented(spec_path, repo_root, gh=None)
        if implemented:
            if _spec_rows_on_ref(spec_path, repo_root, ref_files):
                owed.append(Owed(kind="spec", path=rel, clear="fr archive --sweep-only"))
            # else: implemented locally only — not landed, so not owed; not
            # held either, since the live plan it names is reported elsewhere.
        elif note and (_PENDING_NOTE_MARK in note or _CROSS_REPO_NOTE_MARK in note):
            held.append(HeldSpec(spec=spec_path.name, note=note))
    return owed, held


def _owed_orphan_journals(repo_root: Path, ref_files: frozenset[str] | None) -> list[Owed]:
    """A plan/spec journal whose owner is already archived — gated on the
    default ref both ways (review finding #2): the journal itself must be on
    the ref (its PR merged), and so must its owner, or a `fr archive --force`
    on an unmerged branch would make an unlanded owner count."""
    owed: list[Owed] = []
    if ref_files is None:
        return owed
    layout = layout_at(repo_root)
    for scope in ("plan", "spec"):
        for slug, p in layout.held(f"journal-{SCOPE_DIRS[scope]}").items():
            rel = p.relative_to(repo_root)
            if str(rel) not in ref_files:
                continue  # the journal itself has not merged yet
            if scope == "plan":
                owner_rel = Path(repo_rel("plan-archived", slug))
                owner_archived = (repo_root / owner_rel).is_dir() and _dir_on_ref(
                    ref_files, owner_rel
                )
            else:
                owner_archived = any(
                    layout.path("spec-archived", name).is_file()
                    and repo_rel("spec-archived", name) in ref_files
                    for name in (f"{slug}-design", slug)
                )
            if owner_archived:
                owed.append(Owed(kind="orphan_journal", path=rel, clear="fr archive --all"))
    return owed


def _owed_orphan_runs(repo_root: Path, ref_files: frozenset[str] | None) -> list[Owed]:
    """A run cursor whose `emitted.plan` is already archived, or one naming no
    plan whose `deliver` is done — gated on the default ref both ways (review
    finding #2): the cursor itself must be on the ref, and a named plan's
    archived owner dir must be too."""
    from fr.archive import deliver_done, emitted_plan

    owed: list[Owed] = []
    if ref_files is None:
        return owed
    for cursor in layout_at(repo_root).held("run").values():
        rel = cursor.relative_to(repo_root)
        if str(rel) not in ref_files:
            continue  # the cursor itself has not merged yet
        plan = emitted_plan(cursor)
        if plan:
            owner_rel = Path(repo_rel("plan-archived", Path(plan).name))
            if _dir_on_ref(ref_files, owner_rel):
                owed.append(Owed(kind="orphan_run", path=rel, clear="fr archive --all"))
            continue
        if deliver_done(cursor):
            owed.append(Owed(kind="orphan_run", path=rel, clear="fr archive --all"))
    return owed


_OWED_OWNERS = ("spec", "plan")
_FEATURE_KINDS = (*(f"journal-{d}" for d in SCOPE_DIRS.values()), *_OWED_OWNERS, "run")
"""The kinds whose files the owed predicates read: a merged feature's tree is laid out
from them as under `repo`. Under quiet nothing is ever moved into an `implemented/`
folder (R25: `fr archive --branch` appends a `merged:` record), so a merged feature's LIVE
plan is what "implemented" means there: it is laid out under the archived plans' directory,
which is where the predicates look for a plan that is done, under its id and under every name
it had before a conversion, which a spec's table or a cursor may still call it by."""


_NAMES_PLANS = tuple(f"{KIND_DIRS[kind]}/" for kind in ("spec", "run"))
"""What names a plan that may be another feature's: a spec's table, a run's record."""


def _merged_feature_trees(
    repo_root: Path, early_runs: list[Owed]
) -> list[tuple[MergedFeature, dict[str, str]]]:
    """Every merged, not yet archived feature outside `repo` with its files of
    `_FEATURE_KINDS` (repo-relative path -> text), read through the view in one pass per
    kind. `merged_features` decides "merged" (as `_feature_sweep` does for plans); a
    feature whose `merged:` record agrees is archived and left out. `ViewUnreachable`
    when the ref cannot be read: unread is never "owes nothing". `ViewFileError` when a
    file of one of those merged features cannot be read; another feature's is named on
    stderr and skipped."""
    from fr.artifacts.view import FileProblem, own_problems, view_for
    from fr.placement.merged import merged_features

    layout = layout_for(repo_root)
    merged = merged_features(layout, repo_root)
    if not merged.features:
        return []
    from fr.run.early_merge import Snapshots, archive_target
    from fr.run.model import RunStateError, parse_run_state

    live = [f for f in merged.features if not f.cached]
    view = view_for(repo_root)
    problems: list[FileProblem] = []
    runs = view.every("run", problems=problems)
    # Assign unfinished deliveries to this predicate alone, never to the legacy
    # orphan sweep merely because their plan also landed. Include old archives.
    candidates: list[tuple[MergedFeature, str]] = []
    for feature in merged.features:
        files = runs.get(feature.feature, {})
        for name, text in list(files.items()):
            try:
                state = parse_run_state(text)
            except RunStateError:
                continue
            delivery = state.steps.get("deliver")
            if delivery is None and state.cursor != "deliver":
                continue
            if delivery is not None and delivery.state == "done":
                continue
            del files[name]
            if state.cursor == "deliver":
                candidates.append((feature, name.removesuffix(".yaml")))
    if candidates:
        snapshots = Snapshots(repo_root, layout, (f for f, _ in candidates))
        for feature, served in candidates:
            try:
                result = snapshots.closure(merged, feature, served)
                if result and not result[1]:
                    target = archive_target(layout, result[0])
                    path = layout.path("run", served, feature=feature.feature)
                    early_runs.append(
                        Owed(
                            "orphan_run",
                            Path(layout.name_of(path)),
                            archive_branch_command(target),
                            feature.feature,
                        )
                    )
            except SettingsError:
                continue  # no established landing and prerequisites: no archive advice
    if not live:
        return []
    per_kind = {
        kind: runs if kind == "run" else view.every(kind, problems=problems)
        for kind in _FEATURE_KINDS
    }
    # a merged feature's own bad file fails the read; another feature's is named (p7-r1)
    own_problems(problems, [f.feature for f in live])

    def names(kind: str, name: str, home: str = "plan-archived") -> Iterator[str]:
        plan, _, inside = name.partition("/")
        if kind != "plan":
            yield file_rel(kind, name)
            return
        for known in sorted(layout.known_as("plan", plan) | {plan}):
            yield file_rel(home, f"{known}/{inside}")

    done = {f.feature for f in merged.features}

    def elsewhere(feature: str, tree: Mapping[str, str]) -> dict[str, str]:
        """The plans a text of *feature* names that another feature has: made on a branch of
        its own, a plan is no less there. One that has not merged is still active."""
        said = "\n".join(text for rel, text in tree.items() if rel.startswith(_NAMES_PLANS))
        return {
            rel: text
            for fid, files in per_kind["plan"].items() if fid != feature
            for name, text in files.items() if name.endswith("/_meta.yaml")
            for rel in names("plan", name, "plan-archived" if fid in done else "plan")
            if Path(rel).parent.name in said
        }  # fmt: skip

    trees = []
    for f in live:
        tree = {
            rel: text
            for kind, by_feature in per_kind.items()
            for name, text in by_feature.get(f.feature, {}).items()
            for rel in names(kind, name)
        }
        trees.append((f, elsewhere(f.feature, tree) | tree))
    return trees


def _owed_in_features(repo_root: Path) -> tuple[dict[OwedKind, list[Owed]], list[HeldSpec]]:
    """The owed predicates of `repo`, run over each merged feature's tree: it is laid out
    as under `repo` in a scratch directory, and every file of it counts as on the ref (a
    merged feature is on the default ref by definition, R17). Paths come back below the
    placement's root and `clear` is `fr archive --branch <its branch>` (R25)."""
    found: dict[OwedKind, list[Owed]] = {
        "debug_journal": [], "spec": [], "orphan_journal": [], "orphan_run": []
    }  # fmt: skip
    held: list[HeldSpec] = []
    layout = layout_for(repo_root)
    early_runs: list[Owed] = []
    for feature, tree in _merged_feature_trees(repo_root, early_runs):
        with tempfile.TemporaryDirectory(prefix="fr-owed-") as scratch:
            root = Path(scratch).resolve()
            for rel, text in tree.items():
                target = (root / rel).resolve()
                if not target.is_relative_to(root):
                    raise SettingsError(f"{rel!r} of {feature.feature} would land outside {root}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8", errors="surrogateescape")
            on_ref = frozenset(tree)
            spec_owed, spec_held = _owed_specs(root, on_ref)
            held += spec_held
            for owed in (
                *_owed_debug_journals(root, on_ref),
                *spec_owed,
                *_owed_orphan_journals(root, on_ref),
                *_owed_orphan_runs(root, on_ref),
            ):
                found[owed.kind].append(
                    replace(
                        owed,
                        path=Path(layout.name_of(layout.emitted(owed.path.as_posix()))),
                        clear=archive_branch_command(feature.branch or feature.feature),
                        feature=feature.feature,
                    )
                )
    found["orphan_run"].extend(early_runs)
    return found, held


def owed_artifacts(repo_root: Path, evidence: MergeEvidence) -> OwedArtifacts:
    """The ONE definition of "live, but its PR already merged" (§C). Reads the
    working tree and `evidence` only — no forge call, no fetch, no mutation.

    ``evidence.ref`` is materialized into `ref_files` (review finding #3)
    with exactly ONE `git ls-tree -r` call, reused by every check below —
    never a per-candidate `file_on_ref` subprocess.

    `fr status` prints this to tell an operator what a `fr pickup --branch`
    closeout left behind; `fr archive --all` iterates the same list to clear
    it. A spec `_spec_fully_implemented` cannot yet clear (a pending slice or
    an unresolved cross-repo row) is reported in `held`, never silently
    dropped (R5) — but only once its OWN spec file has landed on the default
    ref; a spec that exists only on the current branch is neither owed nor
    held (review finding #1).

    Outside `repo` (R5) the artifacts of every merged feature are read from the view,
    not from this checkout, which owns none of them (`_owed_in_features`).
    """
    from fr.artifacts.paths import outside_repo

    owed: list[Owed] = []
    if outside_repo(repo_root) is not None:
        by_kind, held = _owed_in_features(repo_root)
        owed.extend(by_kind["debug_journal"])
        owed.extend(_owed_plans(repo_root, evidence))
        owed.extend(by_kind["spec"])
        owed.extend(by_kind["orphan_journal"])
        owed.extend(by_kind["orphan_run"])
        return OwedArtifacts(owed=tuple(owed), held=tuple(held))
    ref_files = _ref_tree(repo_root, evidence.ref.ref) if evidence.ref is not None else None
    owed.extend(_owed_debug_journals(repo_root, ref_files))
    owed.extend(_owed_plans(repo_root, evidence))
    spec_owed, held = _owed_specs(repo_root, ref_files)
    owed.extend(spec_owed)
    owed.extend(_owed_orphan_journals(repo_root, ref_files))
    owed.extend(_owed_orphan_runs(repo_root, ref_files))
    return OwedArtifacts(owed=tuple(owed), held=tuple(held))


# --- close-out under quiet and stealth: one write (spec 2026-12-03 R8-R12) ----------

CloseOutState = Literal["closed", "already", "held"]


class CloseOutRefused(SettingsError):  # noqa: N818 - reads as the state it names
    """A close-out that may not run at all (the `repo` placement, a feature id that is no
    path segment, an unmerged feature, a write that did not land): nothing is recorded on
    the placement branch. *filed* names the issues it filed on the forge before the
    refusal (review p5-r4): the next run reuses them by their marker."""

    def __init__(self, message: str, *, filed: tuple[tuple[str, str], ...] = ()) -> None:
        super().__init__(message)
        self.filed = filed


@dataclass(frozen=True)
class Hold:
    """One reason a close-out is held, and the commands that clear it."""

    reason: str
    commands: tuple[str, ...] = ()


@dataclass(frozen=True)
class CloseOut:
    """What `close_out` did: `closed` (one commit, one push), `already` (the close-out's own
    `merged:` record was there: nothing written), or `held` (nothing recorded on the
    placement branch; `holds` says why, and `filed` names any issue filed before it)."""

    state: CloseOutState
    feature: str
    branch: str | None = None
    merged: str | None = None
    holds: tuple[Hold, ...] = ()
    filed: tuple[tuple[str, str], ...] = ()
    """`(qualified finding id, issue url)` of every finding filed or reused."""
    commit: str | None = None
    notices: tuple[str, ...] = ()


class CloseOutForge(Protocol):
    """The forge a close-out reads and writes: a head branch's merged PRs (a squash or
    rebase merge) and the issue client the findings are filed with, in `repo`."""

    repo: str

    def merged_prs(self, branch: str) -> list[MergedPr]: ...

    def issues(self) -> GhClient: ...


class ClientCloseOutForge:
    """`CloseOutForge` over the `GhClient` adapter."""

    def __init__(self, client: GhClient, repo: str) -> None:
        from fr.placement.merged import ClientMergedPrs

        self.repo = repo
        self._client = client
        self._merged = ClientMergedPrs(client, repo)

    def merged_prs(self, branch: str) -> list[MergedPr]:
        return self._merged.merged_prs(branch)

    def issues(self) -> GhClient:
        return self._client


def close_out_forge(product_root: Path) -> tuple[CloseOutForge | None, str]:
    """The forge a close-out of *product_root* uses, or (None, why not). Never raises."""
    from fr import _hosts

    slug = _hosts.origin_slug(Path(product_root))
    if not slug:
        return None, "no origin remote names a forge repository"
    try:
        from fr.hostclient import client_for

        client = client_for(Path(product_root))
    except Exception as e:  # noqa: BLE001 - a forge that cannot be built is "none"
        return None, f"{type(e).__name__}: {e}"
    return ClientCloseOutForge(client, slug), ""


def _close_out_id(layout: Layout, feature: str) -> str:
    """The id of the feature that *feature* names in *layout*: its branch (`feat/a`), its id, or
    one it had before. `CloseOutRefused` when none has it, or when which one cannot be told."""
    try:
        of_branch = layout.feature_of_branch(feature)
        if of_branch is not None:
            return of_branch
        home = layout.home_of(layout.record_dir(feature) / "x")
        assert home is not None  # a record's directory is in a feature
        if any(f.id == home.feature for f in layout.features()):
            return home.feature
    except SettingsError as e:
        raise CloseOutRefused(f"cannot close out {feature!r}: {e}; nothing was written") from e
    raise CloseOutRefused(
        f"{feature!r} has no feature root on the placement branch; nothing to close out"
    )


@dataclass
class _Reading:
    """What the view says about one feature's runs: the holds, the out-of-scope findings
    to file, and the notices."""

    holds: list[Hold] = field(default_factory=list)
    ends: list[OpenEnd] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    owed: dict[str, str] = field(default_factory=dict)
    """The gates whose latest pass says the walks are owed, each with its tracker (R7):
    their steps are left open, and their rows are linked to the tracker."""
    spec_slug: str | None = None
    """The feature's spec slug: the fragment a tracker link amends (R7)."""
    read_after: set[tuple[str, str]] = field(default_factory=set)
    """`(kind, key)` of every journal recorded after the merge that a run's name read: one
    the feature holds and nobody read holds the close-out (#2048)."""
    unread_why: dict[tuple[str, str], str] = field(default_factory=dict)
    """Why one of those a run DOES name was not read: its own journal is not in the feature."""
    named: dict[tuple[str, str], tuple[str, str]] = field(default_factory=dict)
    """`(kind, the name a run's cursor gives) -> (that run, its after-merge path)` of every spec
    and plan journal a run names, noted before anything about the run can hold (review t8-2)."""
    held_runs: set[str] = field(default_factory=set)
    """The runs whose reading held before their journals were read."""


def _gate_passes(view: ArtifactView, fid: str) -> tuple[dict[str, str], frozenset[str]]:
    """`(owed gate -> tracker, every gate with a pass)` from *fid*'s `after-merge/` directory
    `gate-passes.yaml` (spec 2026-12-03 R7), the latest pass of each gate deciding.
    `ValueError` for a record that does not parse: never read as "every walk ran"."""
    from fr.verification.gate_passes import FILE_NAME, parse

    text = view.ledger_file(FILE_NAME, feature=fid)
    if text is None:
        return {}, frozenset()
    latest = {p.gate: p for p in parse(text).passes}
    owed = {g: p.tracker for g, p in latest.items() if p.walks == "owed" and p.tracker}
    return owed, frozenset(latest)


def _gated_rows(root: Path, branch: str) -> tuple[Any, ...]:
    """The rows each post-merge gate of *branch*'s run gates, as the default branch reads
    them (`fr.triage.ledger.gated_rows_at`, the driver's own read): what an
    owed pass's tracker is linked to (R7). `TriageError` or `GitError` when unreadable."""
    from fr.triage.gitseam import Checkout
    from fr.triage.ledger import gated_rows_at

    checkout = Checkout(Path(root))
    return gated_rows_at(checkout, f"origin/{checkout.default_branch()}", branch).rows


def _link_owed_rows(
    root: Path, space: ArtifactSpace, fid: str, branch: str, reading: _Reading
) -> Hold | None:
    """R7: link each owed gate's tracker to every row of that gate that does not cite it
    yet, one link-only amendment in the merged feature's `after-merge/` directory, committed and
    pushed. The rows keep their status (walk-owed). A Hold when the rows cannot be read or
    the link does not land: the close-out records nothing then."""
    from fr.acceptance.fold import load_effective
    from fr.acceptance.model import AcceptanceError
    from fr.placement.ledger import LedgerTarget
    from fr.record import apply as engine
    from fr.record.model import AcceptanceItem, StepRecord
    from fr.triage.errors import TriageError

    try:
        rows = _gated_rows(root, branch)
    except (TriageError, SettingsError) as e:
        return Hold(f"the rows of the owed gates ({', '.join(reading.owed)}) cannot be read "
                    f"to link their tracker: {e}")  # fmt: skip
    todo = [(r.id, t) for g, t in reading.owed.items() for r in rows
            if r.gate == g and t not in r.issues]  # fmt: skip
    if not todo:
        return None
    if reading.spec_slug is None:
        return Hold("the feature names no spec, so its rows' tracker link has no fragment")
    try:
        current = {r.id: r for r in load_effective(root).rows}
        if unknown := sorted({rid for rid, _ in todo} - set(current)):
            return Hold(f"the owed gates' rows {', '.join(unknown)} are not in the effective "
                        "matrix, so their tracker cannot be linked")  # fmt: skip
        items = tuple(
            AcceptanceItem(
                id=rid, status=current[rid].status, notes=current[rid].notes, issues=(tracker,)
            )
            for rid, tracker in todo
        )
        engine.apply_record(
            root, None, StepRecord(acceptance=items),
            target=engine.RecordTarget(
                feature=reading.spec_slug, ledger=LedgerTarget(space, fid, branch),
                acceptance_links=frozenset(rid for rid, _ in todo),
                message=f"chore(fr): link the owed walks' tracker of {fid}'s rows (R7)",
            ),
        )  # fmt: skip
    except (engine.RecordRefusedError, SettingsError, AcceptanceError) as e:
        return Hold(f"the owed walks' tracker could not be linked to their rows: {e}")
    return None


def _kind_name(rel: str, kinds: tuple[str, ...]) -> tuple[str, str] | None:
    """`(kind, name)` when the cursor-named *rel* is one file or folder directly in one of
    *kinds*' directories, else None (a path from the unreviewed branch: p2-r2)."""
    from fr.artifacts.view import unsafe_path

    for kind in kinds:
        base = f"{repo_rel(kind)}/"
        if rel.startswith(base):
            name = rel.removeprefix(base).rstrip("/")
            if name and "/" not in name and not unsafe_path(name):
                return kind, name
    return None


def _journal(
    view: ArtifactView, branch: str, scope: str, slug: str
) -> tuple[list[JournalEntry], str] | None:
    """The entries of journal *scope*/*slug* of *branch*'s feature at the view's ref, live
    then archived, and the kind it was read from; None when neither exists.
    `JournalParseError` for one that does not parse: never "no entries"."""
    from fr.journal.model import journal_kinds, parse_journal

    for kind in journal_kinds(scope):
        text = view.show(kind, f"{slug}.md", branch=branch)
        if text is not None:
            return parse_journal(text), kind
    return None


def _after_merge_journal(
    view: ArtifactView, fid: str, kind: str, slug: str, read: set[tuple[str, str]]
) -> list[JournalEntry]:
    """The entries recorded after feature *fid* merged in its journal *slug* of *kind*, at the
    view's ref: outcomes and deferrals (spec 2026-12-03 R6, R8a, review p8-r3), read
    after the feature's own. *slug* is the name the run's cursor gives, an old one for a
    converted feature, which the view resolves as it does for the feature's own part (#1934).
    The file read is added to *read* as `(kind, key)`. `JournalParseError` for one that does not
    parse."""
    from fr.journal.model import parse_journal

    found = view.ledger_named(kind, f"{slug}.md", feature=fid)
    if found is None:
        return []
    read.add((kind, found[0]))
    return parse_journal(found[1])


def _run_spec(
    view: ArtifactView, branch: str, plan_kind: str, plan_name: str
) -> tuple[str | None, str | None]:
    """`(spec, problem)`: the spec the plan *plan_name*'s `_meta.yaml` names, as `fr
    archive`'s outcome hold reads it (review p5-r7); a problem when it cannot be read."""
    import yaml

    text = view.show(plan_kind, f"{plan_name}/_meta.yaml", branch=branch)
    if text is None:
        return None, None
    try:
        meta = yaml.safe_load(text)
    except yaml.YAMLError as e:
        return None, f"the plan {plan_name}'s _meta.yaml does not parse: {e}"
    spec = meta.get("spec") if isinstance(meta, dict) else None
    if not isinstance(spec, str) or not spec.strip():
        return None, None
    # A plan names its spec by its file's name, or by its id where every spec's file has one.
    return (spec if "/" in spec else repo_rel("spec", spec.removesuffix(".md"))), None


def _merged_landing(
    merged: MergedFeature, forge: CloseOutForge | None, branch: str, forge_why: str
) -> tuple[str, str]:
    """`(landing, why not)`: the head the feature's PR merged at, which a planless run's
    post-merge tester outcomes must name (`fr gate pass` binds them to it). The feature's
    `landed_head`, with no forge read; else the head of the forge's merged PR of *branch* that
    entered at the feature's merge (or is the one it records); `(UNLANDED, why)` when neither
    tells it. A head that is merely known is never the answer."""
    from fr.hostclient import FORGE_ERRORS
    from fr.tester.post import UNLANDED

    if merged.landed_head is not None:
        return merged.landed_head, ""
    if forge is not None:
        unread: tuple[type[Exception], ...] = (*FORGE_ERRORS, OSError, ValueError)
        try:
            prs = forge.merged_prs(branch)
        except unread as e:
            return UNLANDED, f"the merged PRs of {branch} cannot be read: {e}"
        hit = next((p for p in prs if p.merge_commit == merged.sha or p.number == merged.pr), None)
        if hit is not None and hit.head:
            return hit.head, ""
    why = f" (no forge to ask: {forge_why})" if forge is None and forge_why else ""
    return UNLANDED, f"the head {branch}'s PR merged at cannot be told{why}"


def _planless_post_holds(
    root: Path, state: RunState, selector: str, landing: Callable[[], tuple[str, str]]
) -> list[Hold]:
    """One hold per declared post-merge tester step of planless *state* with no latest bound
    outcome `ran` or `na` for the feature's merged landing (R13, `fr.tester.post`); one hold
    when its declaration or journal cannot be read: unknown is never none."""
    from fr.journal.model import JournalParseError
    from fr.tester.post import PostWalkError, undischarged_post

    head, why = landing()
    try:
        owed = undischarged_post(root, state, head)
    except (PostWalkError, JournalParseError, OSError) as e:
        return [Hold(f"run {state.run}'s post-merge tester steps cannot be read: {e}")]
    at = f"the landing {head[:12]}" if head else f"its landing ({why})"
    command = (f"fr tester gate {selector} --yes",)
    return [
        Hold(f"run {state.run}: {item.what} has no outcome for {at}: {item.why}", command)
        for item in owed
    ]


def _read_feature(
    product_root: Path,
    view: ArtifactView,
    branch: str,
    fid: str,
    landing: Callable[[], tuple[str, str]],
) -> _Reading:
    """Every run of *branch*'s feature, read through the view: a hold per Test Plan step
    with no recorded outcome, per declared post-merge tester step of a planless run with no
    outcome for *landing* (read once, when asked: `_merged_landing`), and per thing that
    cannot be read (fail closed), and the
    out-of-scope findings of each run's spec, plan and debug journals (R11), each naming its
    journal below *froot*, where the write-back goes.

    A run is named by its cursor's own `run:` field only where the layout files that id at the
    cursor's own path: under `repo` its file's name, under the clean layout also the id it had
    before its branch was converted (#2000). The branch is unreviewed, so a cursor whose field
    names any other run holds (review p5-r5). Its spec is the one a step emitted, else the one
    its plan's `_meta.yaml` names; a run that names neither holds, unless it is a debugging run
    (it has no Test Plan) or the repo turned the Test Plan off (review p5-r7)."""
    from fr.archive import (
        OUTCOME_PREFIX,
        _emitted,
        _read_any_version,
        outcome_command,
        outcome_id,
    )
    from fr.archive_followups import ends_of
    from fr.artifacts.view import unsafe_path
    from fr.journal.model import JournalParseError, journal_kinds, spec_journal_slug
    from fr.run.followup import is_planless
    from fr.run.model import RunState, RunStateError, validate_run_id
    from fr.settings import disabled
    from fr.spec import TestPlanHeadingError, test_plan_steps

    out = _Reading()
    layout = layout_for(product_root, read_only=True)
    no_test_plan = disabled(product_root, "test_plan")
    try:  # R7: a gate whose walks are owed leaves its steps open, unheld
        out.owed, passed = _gate_passes(view, fid)
    except ValueError as e:
        out.holds.append(Hold(f"the gate passes of {fid} cannot be read: {e}"))
        return out
    fallback = next((g for g in (OPS, "tester") if g in passed), "tester")
    cursors = {
        name: text
        for name, text in view.files("run", branch=branch).items()
        if name.endswith(".yaml") and "/" not in name and not unsafe_path(name)
    }
    if not cursors:
        out.notices.append(f"{fid} has no run cursor: no Test Plan, no finding read")
    seen_journals: set[tuple[str, str]] = set()
    marks: list[tuple[str | None, int]] = []  # (run, holds before it): which runs held
    for name, text in cursors.items():
        marks.append((None, len(out.holds)))
        served = name.removesuffix(".yaml")
        try:
            validate_run_id(served)
        except RunStateError:
            out.holds.append(Hold(f"run cursor {name!r} of {fid} is not named by a run id"))
            continue
        state = _read_any_version(text)
        if state is None:
            out.holds.append(Hold(f"run cursor {name} of {fid} cannot be read"))
            continue
        if not view.names_run(served, state.run, feature=fid):
            out.holds.append(Hold(
                f"run cursor {name} of {fid} names run {state.run!r}, not {served!r}: "
                "it is read as no run"
            ))  # fmt: skip
            continue
        try:  # the layout filed it here, and it goes into a printed command: a run id too
            validate_run_id(state.run)
        except RunStateError:
            out.holds.append(Hold(f"run cursor {name} of {fid} names no run id: {state.run!r}"))
            continue
        run_id = state.run  # a name the layout files at this cursor: its own, or its old one
        selector = f"--run {shlex.quote(run_id)}"
        emitted: dict[str, str] = {}
        for record in state.steps.values():
            for key in ("spec", "plan", "debug"):
                value = (record.emitted or {}).get(key)
                if value and key not in emitted:
                    # A cursor only the frozen readers parse keeps its old-root bytes;
                    # mapped as `fr archive` maps them (review p2-r8).
                    emitted[key] = _emitted(str(value))
        marks[-1] = (run_id, marks[-1][1])
        _named_by_run(layout, fid, emitted, run_id, out)
        if isinstance(state, RunState) and is_planless(state):
            out.holds += _planless_post_holds(product_root, state, selector, landing)
        journals: list[tuple[str, str]] = []
        plan: tuple[str, str] | None = None
        if "plan" in emitted:
            plan = _kind_name(emitted["plan"], ("plan", "plan-archived"))
            if plan is None:
                out.holds.append(Hold(
                    f"run {run_id} names the plan {emitted['plan']!r}, which is not a plan "
                    f"of feature {fid}"
                ))  # fmt: skip
                continue
        spec_rel = emitted.get("spec")
        if spec_rel is None and plan is not None:
            spec_rel, problem = _run_spec(view, branch, *plan)
            if problem is not None:
                out.holds.append(Hold(f"run {run_id}: {problem}"))
                continue
        if spec_rel is None and not no_test_plan and "debug" not in emitted:
            out.holds.append(Hold(
                f"run {run_id} names no spec (no step emitted one, and no plan of it names "
                "one): its Test Plan cannot be checked"
            ))  # fmt: skip
            continue
        if spec_rel is not None:
            found = _kind_name(spec_rel, ("spec", "spec-archived"))
            if found is None:
                out.holds.append(Hold(
                    f"run {run_id} names the spec {spec_rel!r}, which is not a spec "
                    f"of feature {fid}"
                ))  # fmt: skip
                continue
            kind, spec_name = found
            spec_text = view.show(kind, spec_name, branch=branch)
            if spec_text is None:
                out.holds.append(Hold(
                    f"run {run_id}'s spec {spec_rel} is not on the placement branch "
                    f"at {view.ref}"
                ))  # fmt: skip
                continue
            slug = spec_journal_slug(Path(spec_name).stem)
            shown = view.shown_name(kind, spec_name, feature=fid)  # whose, and as it is now
            out.spec_slug = out.spec_slug or slug  # the fragment, as `spec_slug_of`
            journals.append(("spec", slug))
            try:
                steps = [] if no_test_plan else test_plan_steps(spec_text, source=spec_rel)
                read = _journal(view, branch, "spec", slug) if steps else None
                after = (
                    _after_merge_journal(view, fid, "journal-specs", slug, out.read_after)
                    if steps
                    else []
                )
            except TestPlanHeadingError as e:
                out.holds.append(Hold(str(e)))
                continue
            except JournalParseError as e:
                out.holds.append(Hold(f"the spec journal {slug} cannot be read: {e}"))
                continue
            done = {  # the frozen root's outcomes, then the `after-merge/` directory's (R6, R8a)
                e.id
                for e in [*(read[0] if read else []), *after]
                if e.resolves is None and e.id.startswith(OUTCOME_PREFIX)
            }
            for step in steps:
                if outcome_id(step.n) in done:
                    continue
                if (tracker := out.owed.get(step.gate or fallback)) is not None:
                    out.notices.append(
                        f"{shown}: Test Plan step {step.n} is left open: the walks of "
                        f"gate {step.gate or fallback} are owed, tracked by {tracker} (R7)"
                    )
                    continue
                out.holds.append(Hold(
                    f"{shown}: Test Plan step {step.n} has no recorded outcome: "
                    f"{step.text}",
                    tuple(outcome_command(selector, step.n)),
                ))  # fmt: skip
        if plan is not None:
            journals.append(("plan", plan[1]))
        # A planless run's one journal: what the operator marked in it waits for this
        # (spec 2026-12-batch-review-convergence R8).
        debug = _kind_name(emitted.get("debug", ""), journal_kinds("debug"))
        if debug is not None:
            journals.append(("debug", debug[1].removesuffix(".md")))
        for scope, slug in journals:
            if (scope, slug) in seen_journals:
                continue
            seen_journals.add((scope, slug))
            try:
                read = _journal(view, branch, scope, slug)
                if read is None:
                    _named_but_absent(view, fid, scope, slug, run_id, out)
                    continue
                entries, kind = read
                entries = entries + _after_merge_journal(view, fid, kind, slug, out.read_after)
            except JournalParseError as e:
                out.holds.append(Hold(f"the {scope} journal {slug} cannot be read: {e}"))
                continue
            ends = ends_of(
                scope, slug, entries, layout.path(kind, slug, feature=fid),
                layout.after_merge(fid, kind, slug),
            )  # fmt: skip
            out.ends += [e for e in ends if e.state == "out-of-scope"]
    stops = [start for _, start in marks[1:]] + [len(out.holds)]
    out.held_runs = {run for (run, start), stop in zip(marks, stops) if run and stop > start}
    _unread_after_merge(view, layout, fid, out, cursors=bool(cursors))
    return out


def _recorded_name(layout: Layout, fid: str, kind: str, key: str) -> str:
    """The path on the placement branch of *fid*'s journal *key* (as `ledger` keys it) of *kind*
    recorded after its merge (`features/<YYYY-MM>/<name>/after-merge/plan-journal-<folder>.md`),
    for a message; the key itself when the layout cannot place it."""
    from fr.artifacts.paths import AmbiguousArtifactError
    from fr.settings import SettingsError

    try:
        return layout.name_of(layout.after_merge(fid, kind, PurePosixPath(key).stem))
    except SettingsError, AmbiguousArtifactError, ValueError:
        return key


AFTER_MERGE_JOURNALS = ("journal-specs", "journal-plans")
"""The kinds of journal a feature's `after-merge/` directory holds that the close-out reads."""


def _named_by_run(
    layout: Layout, fid: str, emitted: Mapping[str, str], run_id: str, out: _Reading
) -> None:
    """Note the spec and plan journals the run *run_id* names (its cursor's *emitted*), with the
    path of each one's after-merge part, before anything about the run can hold: an unread
    after-merge journal is then said to be the one a run names, never one no run names."""
    from fr.journal.model import spec_journal_slug

    for scope, kind in (("spec", "journal-specs"), ("plan", "journal-plans")):
        value = emitted.get(scope)
        if not value:
            continue
        name = PurePosixPath(value.rstrip("/"))
        slug = spec_journal_slug(name.stem) if scope == "spec" else name.name
        if (place := _after_merge_target(layout, fid, kind, slug)) is not None:
            out.named.setdefault((kind, place), (run_id, slug))


def _after_merge_target(layout: Layout, fid: str, kind: str, slug: str) -> str | None:
    """The placement-branch path of the after-merge part of *fid*'s journal *slug* of *kind*
    (a name a cursor gives, an old one for a converted feature); None when the layout cannot
    place it."""
    from fr.artifacts.paths import AmbiguousArtifactError
    from fr.settings import SettingsError

    try:
        found = layout.id_of(layout.path(kind, slug, feature=fid))
        if found is None:
            return None
        return layout.name_of(layout.after_merge(fid, kind, found[1]))
    except SettingsError, AmbiguousArtifactError, ValueError:
        return None


def _named_but_absent(
    view: ArtifactView, fid: str, scope: str, slug: str, run_id: str, out: _Reading
) -> None:
    """Note why the journal *slug* recorded after *fid*'s merge, which run *run_id* names, is
    not read: the journal it continues is not in the feature (review d-r1)."""
    from fr.journal.model import journal_kinds

    kind = journal_kinds(scope)[0]
    found = view.ledger_named(kind, f"{slug}.md", feature=fid)
    if found is not None:
        out.unread_why.setdefault(
            (kind, found[0]),
            f"run {run_id} names that journal, but the {scope} journal it continues is not in "
            f"{fid}, so the close-out cannot read it: restore that journal, then retry",
        )


def _unread_after_merge(
    view: ArtifactView, layout: Layout, fid: str, out: _Reading, *, cursors: bool
) -> None:
    """A hold for each spec or plan journal recorded after *fid* merged that no journal its runs
    name read (#2048): what it records, an outcome or a deferral, would be missed, and a finding
    it deferred filed again. Nothing reads it, so nothing may be written in its place."""
    for kind in AFTER_MERGE_JOURNALS:
        for key in view.ledger(kind, feature=fid):
            if (kind, key) in out.read_after:
                continue
            shown = _recorded_name(layout, fid, kind, key)
            why = out.unread_why.get((kind, key)) or _why_unread(fid, kind, shown, out, cursors)
            out.holds.append(Hold(f"{shown} was recorded after {fid} merged, and {why}"))


def _why_unread(fid: str, kind: str, shown: str, out: _Reading, cursors: bool) -> str:
    """Why the after-merge journal *shown* of *kind* was not read, and what to do. A run's
    cursor is frozen with its feature and no fr command edits what it emitted, so the remedy is
    never to name the file from the run: it names where its entries can go (review t8-3)."""
    if not cursors:
        return (
            f"{fid} has no run cursor, so no run names that journal and the close-out cannot "
            "read it: restore the run cursor that wrote it, then retry"
        )
    run = out.named.get((kind, shown))
    if run is not None and run[0] in out.held_runs:
        return (
            f"run {run[0]} names that journal, but the close-out could not read it because "
            f"run {run[0]} holds above: clear that hold, then retry"
        )
    if run is not None:
        return f"run {run[0]} names that journal, but the close-out did not read it"
    scope = "spec" if kind == "journal-specs" else "plan"
    targets = sorted(place for (k, place) in out.named if k == kind)
    if not targets:
        return (
            f"no run of {fid} names a {scope} journal, so the close-out cannot read it and its "
            "entries have no journal to go in: take it out of after-merge/ once what it "
            "records is kept elsewhere, then retry"
        )
    return (
        f"no run of {fid} names that journal, so the close-out cannot read it. Record what it "
        f"holds in {' or '.join(targets)} (the {scope} journal its runs name; their cursors "
        "are frozen with the feature), take it out of after-merge/, then retry"
    )


def _closed_already(
    view: ArtifactView, space: ArtifactSpace, product_root: Path, fid: str, branch: str,
    froot: Path,
) -> tuple[MergedFeature | None, bool, bool]:  # fmt: skip
    """`(the merged feature, closed, pushed)`: read first (R8). Only a record the close-out
    wrote (`closeout: true`) counts: `fr archive --branch` appends one with no outcome
    check and no filing (review p5-r1). It is read at the ref and in the placement
    worktree; merged status (git, or a corroborated record: no forge) says whether it
    agrees with the merge. *pushed*: it is on the ref, not only committed locally."""
    from fr.placement.merged import merged_features, parse_cache, read_cache

    at_ref, bad = parse_cache(view.merge_records(branch=branch) or "")
    local, bad_local = read_cache(froot)
    if bad or bad_local:  # unreadable is never "not closed out" (R3, l-errors-r6)
        raise CloseOutRefused(
            f"cannot tell whether {fid} was closed out: "
            f"{bad or bad_local}; fix {fid}'s merged.yaml on the placement branch, then retry"
        )
    if not any(r.closeout for r in (*at_ref, *local)):
        return None, False, False
    feature = merged_features(space, product_root).get(fid)
    if feature is None:
        return None, False, False
    pushed = any(r.closeout and r.merged == feature.sha for r in at_ref)
    return feature, pushed or _closed_locally(froot, feature.sha), pushed


def _closed_locally(froot: Path, sha: str) -> bool:
    """Whether the placement worktree holds the close-out's own record of the merge *sha*:
    asked again under the placement's lock, so two close-outs that both passed the first
    read record and file once (review p5-r3)."""
    from fr.placement.merged import read_cache

    return any(r.closeout and r.merged == sha for r in read_cache(froot)[0])


def _filing(
    product_root: Path, ends: list[OpenEnd], forge: CloseOutForge | None,
    forge_why: str = "",
) -> tuple[list[Filed], list[Hold], list[str]]:  # fmt: skip
    """File each out-of-scope finding as one issue, as `fr archive --issues` does under
    `repo` (R11): the same filing code, the same marker, the same body. A finding that
    cannot be filed is a hold, never a silent skip; `forge.issues: off` or `tracking:
    none` leaves them in the journal, as under `repo`."""
    from fr import archive_followups as af
    from fr.run.closeout import services_invalid_text
    from fr.services import ServicesError
    from fr.settings import ForgeQuietError, require_forge

    if not ends:
        return [], [], []
    try:
        require_forge(product_root, "issues", "labels")
    except ForgeQuietError as e:
        return [], [], [f"out-of-scope findings stay in the journal: no tracker ({e})"]
    except ServicesError as e:
        return [], [Hold(f"{services_invalid_text(e)}: the findings cannot be filed")], []
    qids = ", ".join(e.qid for e in ends)
    if forge is None:
        why = f": {forge_why}" if forge_why else ""
        return [], [Hold(f"no forge to file the out-of-scope findings with ({qids}){why}")], []
    filed = af.file_open_ends(product_root, ends, forge.issues(), forge.repo)
    holds = [
        Hold(f"could not file {f.end.qid}: {f.error or 'no issue'}") for f in filed if f.url is None
    ]
    return [f for f in filed if f.url is not None], holds, []


def _ends_on_disk(froot: Path, ends: list[OpenEnd], fix: str) -> None:
    """`CloseOutRefused` unless every finding's journal entry is in the placement worktree
    below *froot*, where its deferral is written back: the view read it at the ref, and a
    worktree behind the ref lacks it (review p5-r6). Checked before any issue is filed."""
    from fr.journal.model import JournalParseError, parse_journal

    top = froot.resolve()
    for end in ends:
        path = end.path
        if not path.resolve().is_relative_to(top):
            raise CloseOutRefused(f"the journal of {end.qid} is not below {froot}")
        try:
            entries = parse_journal(path.read_text(encoding="utf-8")) if path.is_file() else []
        except (OSError, JournalParseError) as e:
            raise CloseOutRefused(f"the journal of {end.qid} cannot be read at {path}: {e}") from e
        if not any(e.id == end.id and e.resolves is None for e in entries):
            raise CloseOutRefused(
                f"the placement worktree is behind the placement branch: {end.qid} is there "
                f"but not in {path}. Bring it up to date ({fix}) and run it again"
            )


@dataclass
class _Plan:
    """What the close-out writes, decided before the lock and finished under it."""

    feature: MergedFeature
    ends: list[OpenEnd]
    forge: CloseOutForge | None
    notices: list[str]
    filed: list[Filed] = field(default_factory=list)
    forge_why: str = ""  # why *forge* is None, when the caller knows (l-errors-r2)

    def filed_pairs(self) -> tuple[tuple[str, str], ...]:
        return tuple((f.end.qid, str(f.url)) for f in self.filed)


class _Abort(Exception):  # noqa: N818 - not a SettingsError: no push refusal may wrap it
    """Raised under the placement's lock to end the close-out with *result* (`already`,
    `held`) or *refusal*, nothing written: `atomic_push` turns a `SettingsError` into a
    push refusal, so this one must not be one."""

    def __init__(
        self, result: CloseOut | None = None, refusal: CloseOutRefused | None = None
    ) -> None:
        super().__init__(str(refusal) if refusal is not None else "")
        self.result = result
        self.refusal = refusal


def _under_lock(product_root: Path, froot: Path, fid: str, branch: str, plan: _Plan,
                fix: str) -> list[Path]:  # fmt: skip
    """The close-out's work under the placement's lock, in order: ask again whether it is
    closed out (p5-r3), check the findings' journals are on disk (p5-r6), file them (so two
    close-outs never file twice), then write. `_Abort` ends it with nothing written."""
    sha = plan.feature.sha
    if _closed_locally(froot, sha):
        raise _Abort(CloseOut("already", fid, branch, sha))
    try:
        _ends_on_disk(froot, plan.ends, fix)
    except CloseOutRefused as e:
        raise _Abort(refusal=e) from e
    filed, holds, notes = _filing(product_root, plan.ends, plan.forge, plan.forge_why)
    plan.filed = filed
    plan.notices += notes
    if holds:
        raise _Abort(CloseOut("held", fid, branch, sha, holds=tuple(holds),
                              filed=plan.filed_pairs(), notices=tuple(plan.notices)))  # fmt: skip
    try:
        return _record_writes(product_root, froot, plan.feature, filed)
    except CloseOutRefused as e:
        raise _Abort(refusal=CloseOutRefused(str(e), filed=plan.filed_pairs())) from e


def _record_writes(
    product_root: Path, froot: Path, feature: MergedFeature, filed: list[Filed]
) -> list[Path]:
    """Write the close-out's files, every one below *froot* (R12): the close-out's own
    `merged:` record (`closeout: true`) and the feature's heads, each filed finding's deferral, and
    the repricing of the feature's own usage files. `CloseOutRefused` before the first
    byte for a path that is not below it."""
    import os

    from fr import archive_followups as af
    from fr.placement import merged as merged_status
    from fr.usage.backfill import refresh_archived

    top = froot.resolve()
    for f in filed:
        if not f.end.path.resolve().is_relative_to(top) or not f.end.path.is_file():
            raise CloseOutRefused(
                f"the journal of {f.end.qid} is not in {froot} on the placement worktree "
                "(fetch the placement branch and retry)"
            )
    written: list[Path] = []
    for f in filed:
        path = af.write_back(f)
        if path not in written:
            written.append(path)
    written.append(
        merged_status.append_record(
            froot, feature.sha, pr=feature.pr, closeout=True, **merged_status.proof(feature)
        )
    )
    for head in feature.heads:
        added = merged_status.record_head(froot, head)
        if added is not None and added not in written:
            written.append(added)
    report = refresh_archived(product_root, os.environ, feature=feature.feature)
    for path in report.refreshed:
        if not path.resolve().is_relative_to(top):  # held by refresh_archived; kept here too
            raise CloseOutRefused(f"repricing wrote {path}, outside {froot}")
        written.append(path)
    return written


def _commit_stealth_close_out(
    product_root: Path, space: ArtifactSpace, froot: Path, fid: str, branch: str,
    plan: _Plan, message: str,
) -> str | None:  # fmt: skip
    """Under stealth: everything under the tracking worktree's lock (review p5-r8), in
    `commit_and_push`'s commit step, then its compare-and-swap push. A push that does not
    land puts every written file back."""
    from fr.artifacts.commit import CommitOutcome, StealthPushError, commit_paths
    from fr.placement import stealth

    found = stealth.marker_tracking(product_root)
    if found is None:
        raise CloseOutRefused("placement stealth: no tracking ref is recorded")
    wt = stealth.tracking_root(space)
    written: list[Path] = []  # filled under the lock; the same list is put back on failure
    fix = f"git -C {shlex.quote(str(wt))} pull --ff-only"

    def commit(w: Path, _files: object, msg: str) -> CommitOutcome:
        try:
            written.extend(_under_lock(product_root, froot, fid, branch, plan, fix))
            return commit_paths(w, written, msg, tracking_branch=True)
        except BaseException:
            stealth.restore_files(w, written)
            raise

    try:
        outcome = stealth.commit_and_push(
            found[0], wt, written, message, commit,
            target_remote=stealth.origin_url(product_root), target_root=product_root,
        )  # fmt: skip
    except (StealthPushError, SettingsError) as e:
        stealth.restore_files(wt, written)
        raise CloseOutRefused(
            f"the close-out of {fid} is not confirmed on the tracking branch ({e}); nothing "
            "of it is kept here, so run it again",
            filed=plan.filed_pairs(),
        ) from e
    if not outcome.committed:
        stealth.restore_files(wt, written)
        raise CloseOutRefused(f"the close-out was not committed: {outcome.reason}",
                              filed=plan.filed_pairs())  # fmt: skip
    return outcome.sha


def _commit_quiet_close_out(
    product_root: Path, fr_root: Path, froot: Path, fid: str, branch: str, plan: _Plan,
    message: str,
) -> str | None:  # fmt: skip
    """Under quiet: everything inside `atomic_push`'s *record*, under the fr worktree's
    lock, then one push; a push that fails takes the commit back off `fr`."""
    from fr.artifacts.commit import commit_paths
    from fr.git import git_answer
    from fr.git_policy import push as push_policy
    from fr.placement import stealth
    from fr.placement.quiet import QUIET_BRANCH, fr_worktree_problem

    written: list[Path] = []
    fix = f"git -C {shlex.quote(str(fr_root))} merge --ff-only origin/{QUIET_BRANCH}"

    def record() -> str | None:
        nonlocal written
        problem = fr_worktree_problem(fr_root, dirty=False)
        if problem is not None:
            raise _Abort(refusal=CloseOutRefused(problem))
        try:
            written = _under_lock(product_root, froot, fid, branch, plan, fix)
            outcome = commit_paths(fr_root, written, message)
        except BaseException:
            stealth.restore_files(fr_root, written)
            raise
        if not outcome.committed:
            stealth.restore_files(fr_root, written)
            raise _Abort(refusal=CloseOutRefused(
                f"the close-out was not committed: {outcome.reason}", filed=plan.filed_pairs()
            ))  # fmt: skip
        return message

    try:
        push_policy.atomic_push(product_root, fr_root, "origin", QUIET_BRANCH, code=False,
                                record=record)  # fmt: skip
    except push_policy.PushRefusedError as e:
        raise CloseOutRefused(
            f"the close-out of {fid} did not land ({e}); nothing of it is recorded on "
            f"`{QUIET_BRANCH}`, so run it again",
            filed=plan.filed_pairs(),
        ) from e
    done = git_answer(fr_root, "rev-parse", "HEAD")
    return done.stdout.strip() if done.returncode == 0 else None


def _push_pending(product_root: Path, space: ArtifactSpace, fid: str) -> bool:
    """Push a close-out committed on the placement worktree whose push never ran or was
    refused (an earlier run's): True when something was pushed; `CloseOutRefused` when it
    is refused again. Quiet: `atomic_push` with no record (a no-op when nothing is
    pending). Stealth: `stealth.push_pending` (review p5-r8)."""
    from fr.artifacts import paths
    from fr.artifacts.commit import StealthPushError
    from fr.git_policy import push as push_policy
    from fr.placement import stealth
    from fr.placement.quiet import QUIET_BRANCH

    try:
        if space.placement == paths.STEALTH:
            found = stealth.marker_tracking(product_root)
            if found is None:
                raise CloseOutRefused("placement stealth: no tracking ref is recorded")
            return stealth.push_pending(
                found[0], stealth.tracking_root(space),
                target_remote=stealth.origin_url(product_root), target_root=product_root,
            )  # fmt: skip
        pushed = push_policy.atomic_push(product_root, space.root, "origin", QUIET_BRANCH,
                                         code=False)  # fmt: skip
        return bool(pushed)
    except (push_policy.PushRefusedError, StealthPushError, SettingsError) as e:
        if isinstance(e, CloseOutRefused):
            raise
        raise CloseOutRefused(
            f"{fid} is closed out on the local placement branch, but its push did not "
            f"complete ({e}); run it again"
        ) from e


def close_out(
    root: Path, *, feature: str, forge: CloseOutForge | None = None, forge_why: str = ""
) -> CloseOut:
    """Close feature *feature* (its id, or its branch) out under quiet or stealth (R8):
    check its Test Plan outcomes, file its runs' out-of-scope findings as issues, append
    the close-out's `merged:` record and push the placement branch once. No product
    branch, no pull request, no session.

    It first reads the close-out's own `merged:` record (`closeout: true`; `fr archive
    --branch` writes one without it) and returns `already` when it agrees with the merge:
    no commit, no forge write (a record committed but never pushed is pushed). A step with
    no recorded outcome (a planless run's declared post-merge tester step: none bound to the
    head its PR merged at), or anything it cannot read, returns `held` with one `Hold` per
    reason and nothing recorded on the placement branch (R9). The filing, the second read
    of the record and the writes run under the placement's lock, so two close-outs record
    and file once. `CloseOutRefused` for the `repo` placement, a feature id that is no
    path segment, a feature with no root or no merge, and a write that did not land
    (naming any issue filed before it). Reads go through the view (R1); every write lands
    below the feature's own root (R12).

    The caller decides when: the wave driver after a landing whose batch holds no gate,
    a gate walker when the last gate passes (phase 8). *forge_why*: why *forge* is None,
    named in every hold or refusal the missing forge causes (l-errors-r2)."""
    from fr.artifacts import paths
    from fr.placement.modes import reading, refuse_writing

    root = Path(root)
    with reading(False):  # the wave driver, which only reads otherwise, calls this too
        if paths.outside_repo(root) is None:
            raise CloseOutRefused(
                "under the repo placement a close-out moves files and lands by pull request "
                "(`fr pickup --run`); `fr closeout feature` serves quiet and stealth only"
            )
        try:
            refuse_writing(root)
        except SettingsError as e:
            raise CloseOutRefused(f"cannot close out {feature!r}: {e}") from e
        return _close_out(root, feature, forge, forge_why)


def _close_out(root: Path, feature: str, forge: CloseOutForge | None, forge_why: str) -> CloseOut:
    from fr.artifacts import paths
    from fr.placement.merged import merged_features
    from fr.placement.view import placement_view

    view = placement_view(root)
    fid = _close_out_id(view.layout(), feature)
    view = view.of_feature(fid)  # its branch may have had another feature
    space = paths.space_for(root)
    froot = layout_of(space, root).emitted("", feature=fid)
    if not froot.is_dir():
        raise CloseOutRefused(
            f"{fid} is at {view.ref} but not in {space.root}: bring that checkout up to date "
            "and run it again"
        )
    branch = {f.id: f.branch for f in view.features()}[fid]
    if branch is None:
        raise CloseOutRefused(
            f"{fid} has no owning branch at {view.ref}: its feature.yaml names none"
        )
    known, closed, pushed = _closed_already(view, space, root, fid, branch, froot)
    if closed and known is not None:
        if pushed or not _push_pending(root, space, fid):
            return CloseOut("already", fid, branch, known.sha)
        note = f"pushed the close-out of {fid} committed earlier"
        return CloseOut("already", fid, branch, known.sha, notices=(note,))
    mview = merged_features(space, root, forge=forge)
    merged = mview.get(fid)
    if merged is None:
        why = f" (no forge to ask: {forge_why})" if forge is None and forge_why else ""
        raise CloseOutRefused(f"cannot close out {fid}: {mview.no_merge(branch)}{why}")
    landing = functools.cache(functools.partial(_merged_landing, merged, forge, branch, forge_why))
    reading = _read_feature(root, view, branch, fid, landing)
    if not reading.holds and reading.owed:
        if (hold := _link_owed_rows(root, space, fid, branch, reading)) is not None:
            reading.holds.append(hold)
    if reading.holds:
        return CloseOut("held", fid, branch, merged.sha, holds=tuple(reading.holds),
                        notices=tuple(reading.notices))  # fmt: skip
    plan = _Plan(merged, reading.ends, forge, list(reading.notices), forge_why=forge_why)
    message = f"chore(fr): close out {branch} merged at {merged.sha[:12]}"
    try:
        if space.placement == paths.STEALTH:
            sha = _commit_stealth_close_out(root, space, froot, fid, branch, plan, message)
        else:
            sha = _commit_quiet_close_out(root, space.root, froot, fid, branch, plan, message)
    except _Abort as stop:
        if stop.refusal is not None:
            raise stop.refusal from stop
        assert stop.result is not None
        if stop.result.state == "already":
            _push_pending(root, space, fid)
        return stop.result
    return CloseOut("closed", fid, branch, merged.sha, filed=plan.filed_pairs(), commit=sha,
                    notices=tuple(plan.notices))  # fmt: skip


def closed_out_at(view: ArtifactView, branch: str) -> bool:
    """Whether *branch*'s feature holds the close-out's own `merged:` record (`closeout:
    true`) at the view's ref: what the wave driver reads as "archived" under quiet and
    stealth (R8), where no artifact ever leaves the product's default branch. A record
    `fr archive --branch` wrote does not count (review p5-r1). `ViewUnreachable` when the
    ref cannot be read, `CloseOutRefused` when the record does not parse: never "not
    closed out" (l-errors-r6)."""
    from fr.placement.merged import parse_cache

    at_ref, bad = parse_cache(view.merge_records(branch=branch) or "")
    if bad:
        raise CloseOutRefused(f"cannot tell whether {branch} was closed out: {bad}")
    return any(r.closeout for r in at_ref)


def close_out_inputs_changed(root: Path, *, feature: str) -> datetime | None:
    """When the inputs of *feature*'s close-out last changed on the placement ref: the
    newest commit that touched its feature root or its `after-merge/` directory (an outcome, a
    walk, a gate pass recorded there). The wave driver tries a held close-out again only once this
    is later than the hold it recorded (R9, review p8-r5); a hold no read can see (a filing that
    failed) waits for it, or for an explicit `fr closeout feature`. None when no commit touched
    either. Refuses (`CloseOutRefused`, `ViewUnreachable`) as `close_out` would."""
    from fr.artifacts import paths
    from fr.placement.view import placement_view

    if paths.outside_repo(Path(root)) is None:
        raise CloseOutRefused("under the repo placement no close-out is read here")
    view = placement_view(Path(root))
    fid = _close_out_id(view.layout(), feature)
    branch = {f.id: f.branch for f in view.features()}.get(fid)
    if branch is None:
        raise CloseOutRefused(f"{fid} has no owning branch at {view.ref}")
    at = view.last_change(branch, fid)
    return datetime.fromisoformat(at) if at else None


def close_out_here(root: Path, *, feature: str) -> CloseOut:
    """`close_out` with the forge of the checkout at *root* (`close_out_forge`), as the
    wave driver calls it in process (R8): no session, no branch, no pull request."""
    forge, why = close_out_forge(Path(root))
    return close_out(Path(root), feature=feature, forge=forge, forge_why=why)


__all__ = [
    "ArtifactKind",
    "BranchArtifact",
    "ClientCloseOutForge",
    "CloseOut",
    "CloseOutForge",
    "CloseOutRefused",
    "Hold",
    "HeldSpec",
    "Owed",
    "OwedArtifacts",
    "OwedKind",
    "PlanSweep",
    "branch_artifacts",
    "close_out",
    "close_out_forge",
    "close_out_here",
    "close_out_inputs_changed",
    "closed_out_at",
    "journal_scope_and_slug",
    "owed_artifacts",
    "plan_sweep",
]
