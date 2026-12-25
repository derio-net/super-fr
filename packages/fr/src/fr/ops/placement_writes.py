"""The gate stages' writes under quiet and stealth (spec 2026-12-01-gate-blockers-shared R14).

Under repo placement both walkers commit their evidence on the product ops branch, push it
leased and open a housekeeping PR from it. Under quiet and stealth fr's artifacts never sit
on a product branch, so every write goes through the placement instead:

- `require_clean` refuses a stage that starts on a feature root with anything uncommitted:
  a file nobody committed was not written by this stage (another session's, or one written
  while the workspace held unmerged PR code), and must never be committed as its evidence;
- `commit_evidence` commits what the stage wrote in the run's feature root (the audit
  ledger, the evidence its `fr` commands left uncommitted), only on the stage's own paths
  (the run's spec and plan journals, the feature's acceptance fragments): any other
  uncommitted file refuses, named. It goes through fr's one commit seam
  (`fr.artifacts.commit.commit_paths`, called for the ops workspace, which acts for the
  feature): the `fr` worktree under quiet, the tracking clone under stealth, whose push
  failure is fatal (R24);
- `push_placement` pushes it: under quiet `fr` alone (`atomic_push`, never forced: a push
  another feature raced is replayed, so no lease is needed); under stealth nothing, the
  tracking clone's commit already pushed with compare-and-swap;
- `archive_record` is the last walker's close-out (spec 2026-12-03-metadata-off-product-branch
  R8, R8a): `fr closeout feature`, one write to the placement branch, and no housekeeping PR.

Kept apart from `fr.ops.gate` and `fr.tester.gate`, which only call in here.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.artifacts import paths
from fr.artifacts.clean_layout import feature_at, unlinked
from fr.artifacts.layout import id_of_rel, layout_at, layout_for, repo_rel, tree_of
from fr.placement.old_layout import MOVED, OldLayout, branch_slug

if TYPE_CHECKING:
    from fr.ops.gate import Gate, OpsTree
    from fr.ops.placement import ArtifactCheckout
    from fr.run.model import RunState


# --- a branch that is not converted yet (R19 of spec 2026-12-12-fr-branch-layout) -------------
#
# The one thing the new fr still writes there is what `fr ops` records: the plan journal, where
# the older fr has it. The conversion carries it into the feature's directory.


def _is_old(checkout: Path, base: str) -> bool:
    from fr.placement.forms import OLD
    from fr.placement.unconverted import commit_of, forms_at

    tip = commit_of(checkout, "HEAD")
    return bool(tip) and forms_at(checkout, tip, base).form == OLD


def _old_layout(root: Path, branch: str) -> OldLayout | None:
    """The old layout of the placement whose root is *root*, for *branch*'s feature, or None
    when the branch is not in it."""
    checkout, base = (root, "") if (root / ".git").exists() else (root.parent, root.name)
    if not (checkout / ".git").exists() or not _is_old(checkout, base):
        return None
    return OldLayout.of_branch(root, branch)


def old_feature_root(root: Path, branch: str) -> Path | None:
    """*branch*'s feature directory below the placement root *root*, while that is in the old
    layout; else None."""
    old = _old_layout(root, branch)
    return None if old is None else old.emitted("")


def old_plan_dir(where: Path, run: RunState, plan_rel: str) -> Path | None:
    """The directory of the run's plan while its feature's directory is an old one: the plan its
    cursor names, live or archived; None when the directory is a clean one."""
    if feature_at(where) is not None:
        return None
    from fr.ops.placement import placement_root

    old = OldLayout(placement_root(where), where.name)
    live, kept = old.emitted(plan_rel), old.path("plan-archived", Path(plan_rel).name)
    return kept if kept.is_dir() and not live.is_dir() else live


def old_journal_rels(co: ArtifactCheckout, scope: str, names: list[str]) -> list[str]:
    """Where the *scope* journal called one of *names* was in the old layout of *co*'s branch:
    its feature's directory, live or archived, then what was recorded after the merge. A spec no
    run named has its journal where the move filed both, under `moved/<spec>` (gh#1995)."""
    from fr.journal.model import journal_read_rels

    old = OldLayout(Path(co.base))
    fids = [old.feature_for_branch(co.branch)] if co.branch else []
    if feature_at(co.toplevel / co.feature_rel) is None:
        fids = [Path(co.feature_rel).name]
    if scope == "spec":
        fids += [branch_slug(f"{MOVED}/{name}") for name in names]
    tops = [t for fid in fids for t in (old.feature(fid), old.record_dir(fid))]
    return [
        (top / rel).as_posix()
        for top in tops
        for name in names
        for rel in journal_read_rels(scope, name)  # type: ignore[arg-type]
    ]


def _branch_for(repo_root: Path) -> str | None:
    from fr.isolation.marker import marker_at
    from fr.placement.quiet import branch_of

    acts = (marker_at(repo_root) or {}).get("acts_for")
    return acts if isinstance(acts, str) else branch_of(repo_root)


def ops_journal(repo_root: Path, slug: str) -> Path:
    """The plan journal that `fr ops` and the DevOps stage write to, for the checkout at
    *repo_root*: on a branch not converted yet, where the older fr has it."""
    from fr.journal.model import archived_journal_path, journal_write_path
    from fr.placement.modes import reading

    with reading(False):
        if paths.outside_repo(repo_root) is not None:
            space, branch = paths.space_for(repo_root), _branch_for(repo_root)
            old = _old_layout(space.root, branch) if branch is not None else None
            if old is not None:
                return unlinked(space.root, old_journal(old, repo_root, slug))
            space.usable()
            return journal_write_path(repo_root, "plan", slug)
        path = journal_write_path(repo_root, "plan", slug)
        if path.is_file():
            return path
        kept = archived_journal_path(repo_root, "plan", slug)
        return kept if kept.is_file() else path


def debug_ops_journal(repo_root: Path, name: str) -> Path:
    """Where `fr ops` records an op of a planless run whose debug journal is *name*: that
    journal before its feature merged, the journal's `after-merge/` part after (nothing else is
    added to a debug journal after the merge). Under `repo` the journal itself, live or kept."""
    from fr.placement.ledger import known_merged

    layout = layout_for(repo_root)
    if layout.archives:
        return layout.journal_parts("journal-debug", name)[0]
    path = layout.path("journal-debug", name)
    home = layout.home_of(path)
    if home is not None and known_merged(repo_root, home.feature):
        return layout.after_merge(home.feature, "journal-debug", name)
    return path


def commit_records(repo_root: Path, files: list[Path], message: str, *, quiet: bool) -> Any:
    """`fr.records_commit.commit_records`, which a branch not converted yet refuses: there the
    files of `fr ops` are committed as they are, in the branch's own checkout."""
    from fr import records_commit
    from fr.artifacts.commit import CommitOutcome, StealthPushError, commit_paths
    from fr.placement import ledger
    from fr.placement.quiet import fr_worktree_lock, fr_worktree_problem
    from fr.settings import SettingsError

    if paths.outside_repo(repo_root) is not None:
        space = paths.space_for(repo_root)
        checkout, base = (
            (space.root, "") if space.placement == paths.QUIET
            else (space.root.parent, space.root.name)
        )  # fmt: skip
        if _is_old(checkout, base) and all(f.is_relative_to(checkout) for f in files):
            if space.placement == paths.STEALTH:
                sha = ledger.commit_stealth(
                    repo_root, space, files, message, StealthPushError, "record"
                )
                return CommitOutcome(True, "committed", tuple(files), message=message, sha=sha)
            with fr_worktree_lock(checkout):
                if (why := fr_worktree_problem(checkout, dirty=False)) is not None:
                    raise SettingsError(why)
                return commit_paths(checkout, files, message, no_verify=True, restore_index=True)
    return records_commit.commit_records(repo_root, files, message, quiet=quiet)


def old_journal(old: OldLayout, repo_root: Path, slug: str) -> Path:
    """The journal of the plan *slug* (its id, or the one the old layout gives it)."""
    from fr.artifacts.layout import layout_for

    known = layout_for(repo_root, read_only=True).known_as("plan", slug)
    for name in sorted(known):
        for plan, journal in (
            ("plan", "journal-plans"),
            ("plan-archived", "journal-archived-plans"),
        ):
            if old.path(plan, name).is_dir():
                return old.path(journal, name)
    return old.path("journal-plans", slug)


def _uncommitted(co: ArtifactCheckout) -> list[str]:
    """The feature root's uncommitted files, read under the shared checkout's lock so no
    other fr command of the repo is half-way through a commit there."""
    from fr.ops.gate import StageFailed
    from fr.placement.quiet import fr_worktree_lock
    from fr.settings import SettingsError

    try:
        with fr_worktree_lock(co.toplevel):
            return co.uncommitted(co.feature_rel)
    except SettingsError as exc:
        raise StageFailed(f"{exc}; nothing was committed", code=2) from exc


def _named(files: list[str]) -> str:
    return ", ".join(files[:5]) + (f" and {len(files) - 5} more" if len(files) > 5 else "")


def _is_fragment(co: ArtifactCheckout, path: str) -> bool:
    """Whether *path* (relative to *co*'s toplevel) is an acceptance fragment, in either
    layout: the pin's walks are read from all of them (`fr.ops.placement._pin_walks`)."""
    rel = path.removeprefix(f"{co.base}/") if co.base else path
    found = tree_of(co.placement).artifact_of(rel) or id_of_rel("/".join(rel.split("/")[2:]))
    return found is not None and found[0] == "acceptance-fragment"


def require_clean(co: ArtifactCheckout) -> None:
    """Refuse (exit 2), naming them, while the run's feature root or any feature's
    acceptance fragments hold uncommitted files (lens l-security-r1: the scope the pin's
    exclusions read): the stage commits what it writes, so whatever is uncommitted before
    it acts is not its own."""
    from fr.ops.gate import StageFailed
    from fr.placement.quiet import fr_worktree_lock
    from fr.settings import SettingsError

    try:
        with fr_worktree_lock(co.toplevel):
            files = sorted(
                {*co.uncommitted(co.feature_rel)}
                | {f for f in co.uncommitted(co.base or ".") if _is_fragment(co, f)}
            )
    except SettingsError as exc:
        raise StageFailed(f"{exc}; nothing was done", code=2) from exc
    if files:
        raise StageFailed(
            f"the feature root in {co.toplevel} has uncommitted files the stage did not "
            f"write ({_named(files)}): another writer's, or an earlier stop's evidence whose "
            "best-effort commit failed (that run said so). Commit or remove them there, then "
            "re-run. Nothing was done",
            code=2,
        )


def stage_owned(gate: Gate, co: ArtifactCheckout, path: str) -> bool:
    """Whether *path* (relative to *co*'s toplevel) is one the stage writes: the run's plan
    journal (a planless run's debug journal) or spec journal (live or archived), or an
    acceptance fragment of the feature."""
    from fr.ops.gate import _spec_slug
    from fr.ops.placement import journal_rels

    t = gate.target
    slug = _spec_slug(t.run)
    journals = {
        *journal_rels(co, *t.evidence),
        *(journal_rels(co, "spec", slug) if slug else ()),
    }
    mine = path.startswith(f"{co.feature_rel}/")
    return path in journals or (mine and _is_fragment(co, path))


def commit_evidence(gate: Gate, tree: OpsTree, co: ArtifactCheckout, message: str) -> None:
    """Commit the stage's own uncommitted files in the run's feature root (`stage_owned`)
    under *message*, through the placement's own commit (R14); nothing when there is none.
    Any other uncommitted file there refuses (exit 2), named, and nothing is committed. A
    commit the seam refuses (a refusal, or a stealth push the tracking repo did not take)
    refuses (exit 2)."""
    from fr.ops.gate import StageFailed

    files = _uncommitted(co)
    if stray := [f for f in files if not stage_owned(gate, co, f)]:
        raise StageFailed(
            f"the feature root in {co.toplevel} has uncommitted files the stage does not "
            f"write ({_named(stray)}); nothing was committed. Commit or remove them there, "
            "then re-run",
            code=2,
        )
    if not files:
        return
    outcome = commit_records(Path(tree.path), [co.toplevel / f for f in files], message, quiet=True)
    if not (outcome.committed or outcome.unchanged):
        raise StageFailed(
            f"the stage's evidence was not committed on the artifact branch: {outcome.reason}",
            code=2,
        )


def repo_records(gate: Gate, root: Path) -> list[str]:
    """The files under `repo` placement that only fr's records of this run live in (the
    run's plan and spec journals, its acceptance fragments), as paths of the workspace at
    *root*; those that exist. Empty once the checkout's artifacts live elsewhere (an op of
    the run moved the placement): they are never committed on a product branch then. Empty
    too while a merge or a rebase is in progress there: staging a conflicted journal would
    mark its conflict resolved."""
    from fr.git import git_answer
    from fr.ops.gate import _spec_slug

    if paths.outside_repo(root) is not None:
        return []
    if any(
        git_answer(root, "rev-parse", "--verify", "--quiet", ref).returncode == 0
        for ref in ("MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD")
    ):
        return []
    from fr.journal.model import SCOPE_DIRS

    t = gate.target
    evidence_scope, evidence_name = t.evidence
    journals = [(SCOPE_DIRS[evidence_scope], evidence_name), ("specs", _spec_slug(t.run))]
    rels = [
        repo_rel(f"{base}-{scope}", slug)
        for base in ("journal", "journal-archived")
        for scope, slug in journals
        if slug
    ]
    fragments = layout_at(root).held("acceptance-fragment").values()
    rels += [f.relative_to(root).as_posix() for f in fragments]
    return [rel for rel in rels if (root / rel).is_file()]


def keep_partial(gate: Gate, message: str, *, push: bool = False) -> None:
    """Commit the stage's own evidence so far: before a step that needs a clean tree, and when
    a stage stops part-way (the next run's clean-start check under quiet and stealth, its
    rebase under `repo`, gh#1978, gh#1990). Nothing is pushed, but with *push* what an artifact
    branch of its own has: before an op, which may convert that branch and refuses over
    unpushed commits (spec 2026-12-12-fr-branch-layout R19). Best effort, its workspace lookup
    included (lens l-errors-r2): a failure is said, and the stop or the result it follows
    stands."""
    from fr.ops.gate import StageFailed
    from fr.ops.placement import artifact_checkout

    try:
        co = artifact_checkout(gate)
        tree = gate.host.workspace(gate.branch)
        if tree is None:
            return
        if co is not None:
            commit_evidence(gate, tree, co, message)
            if push:
                push_placement(gate, tree, co)
        elif rels := repo_records(gate, Path(tree.path)):
            tree.commit_paths(rels, message)
    except Exception as exc:  # noqa: BLE001 — the stop it follows is the failure reported
        why = exc.why if isinstance(exc, StageFailed) else exc
        done = "committed and pushed" if push else "committed"
        gate.say(f"the stage's evidence so far was not {done}: {why}")


def push_placement(gate: Gate, tree: OpsTree, co: ArtifactCheckout) -> None:
    """Push the artifact branch (R14): under quiet the local `fr` alone, in the `fr`
    worktree, never forced; under stealth nothing is left to push. A refused push raises
    (`PushRefusedError`): the caller names it and records nothing."""
    from fr.git_policy import push
    from fr.placement.quiet import QUIET_BRANCH

    if gate.target.placement == paths.STEALTH:
        return
    push.atomic_push(co.toplevel, co.toplevel, "origin", QUIET_BRANCH, code=False)


def close_out_in_process(root: Path, feature: str) -> Any:
    """`fr.closeout.close_out` for *feature* in the checkout at *root*, with the forge the
    product repo names: the `Gate.close_out` port's default (review p8-r1)."""
    from fr.closeout import close_out_here

    return close_out_here(Path(root), feature=feature)


def archive_record(gate: Gate, tree: OpsTree, co: ArtifactCheckout, scope: str) -> list[str]:
    """The last walker's close-out under quiet and stealth (spec
    2026-12-03-metadata-off-product-branch R8, R8a): the evidence committed and pushed
    first, because the close-out reads it at the placement ref, then `close_out` in this
    process (`gate.close_out`), which checks every Test Plan outcome, files the out-of-scope
    findings, appends the close-out's own `merged.yaml` record and pushes the placement
    branch once. No housekeeping PR, and nothing of the product workspace's branch is
    pushed. A held close-out returns one `held:` line per hold, each with the commands that
    clear it, from the structured result (review p8-r1), nothing recorded, so a rerun closes
    out again; a refusal is the stage's failure (exit 2)."""
    from fr.ops.gate import StageFailed, push_branch
    from fr.settings import SettingsError

    t = gate.target
    commit_evidence(gate, tree, co, f"chore({scope}): {t.slug} evidence before the close-out")
    push_branch(gate, tree)
    try:
        result = gate.close_out(Path(tree.path), t.feature_branch)
    except SettingsError as exc:  # CloseOutRefused among them: nothing was recorded
        why = f"the close-out of {t.feature_branch} was refused: {exc}"
        raise StageFailed(why, code=2) from exc
    for note in result.notices:
        gate.say(f"note: {note}")
    for qid, url in result.filed:
        gate.say(f"filed {qid}: {url}")
    if result.state == "held":
        lines = [
            f"held: {h.reason}" + "".join(f"\n      {c}" for c in h.commands) for h in result.holds
        ]
        return lines or ["held: the close-out did not say why"]
    if result.state == "already":
        gate.say(f"already closed out: {result.feature}; nothing written")
    else:
        gate.say(
            f"closed out {result.feature} in one commit {(result.commit or '')[:12]} on the "
            f"artifact branch; no housekeeping PR under placement {t.placement}"
        )
    return []


def skips_in(text: str | None, instance: str) -> set[int]:
    """The PRs *instance* was recorded going ahead of, in a `gate-passes.yaml` *text*
    (gates-and-queue R29d, review p3-r7); None (no file) holds none. A file that does not
    parse raises `ValueError`, naming what is wrong."""
    from fr.verification.gate_passes import parse

    if text is None:
        return set()
    return {s.before for s in parse(text).skips if s.gate == instance}


def _gate_passes(co: ArtifactCheckout) -> Path | None:
    """The `after-merge/gate-passes.yaml` of the feature whose stage this is (gh#2214): the
    feature of the directory *co* names, never one looked up as if the branch were about to
    start one. None while that directory is no feature's of the clean layout."""
    from fr.artifacts.layout import GATE_PASSES

    found = feature_at(co.toplevel / co.feature_rel)
    return None if found is None else co.layout.after_merge(found[1], GATE_PASSES)


def recorded_order_skips(gate: Gate, instance: str) -> set[int]:
    """The skips of *instance* this feature recorded in its `after-merge/gate-passes.yaml`
    (review p3-r7). Under `repo` nothing is recorded, so none. A file that cannot be read
    refuses (exit 2): a skip that may exist is never recorded twice, nor read as absent."""
    from fr.ops.gate import StageFailed
    from fr.ops.placement import artifact_checkout

    co = artifact_checkout(gate)
    target = _gate_passes(co) if co is not None else None
    if target is None:
        return set()
    try:
        return skips_in(target.read_text(encoding="utf-8") if target.is_file() else None, instance)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise StageFailed(
            f"the recorded landing-order skips in {target} cannot be read ({exc}); nothing ran",
            code=2,
        ) from exc


def record_order_skip(gate: Gate, instance: str, before: int, why: str) -> None:
    """Record that *instance* of the run's feature went ahead of PR *before*'s open post-merge
    ops (gates-and-queue R29d): one `order-skip` entry in the feature's
    `after-merge/gate-passes.yaml`, committed and pushed on the placement branch. Under `repo`
    there is no after-merge record, so the skip is refused there (exit 2)."""
    from datetime import UTC, datetime

    from fr.ops.gate import StageFailed
    from fr.ops.placement import artifact_checkout
    from fr.verification.gate_passes import OrderSkip, appended

    co = artifact_checkout(gate)
    if co is None:
        raise StageFailed(
            "a landing-order skip is recorded in the feature's after-merge records, which only "
            "quiet and stealth keep; nothing ran",
            code=2,
        )
    target = _gate_passes(co)
    if target is None:
        raise StageFailed(
            f"{co.feature_rel} is no feature of the clean layout, so there is none to record the "
            "skip in; nothing ran",
            code=2,
        )
    tree = gate.tree()
    at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = OrderSkip(gate=instance, before=before, why=why, at=at)
    text = target.read_text(encoding="utf-8") if target.is_file() else None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(appended(text, entry), encoding="utf-8")
    outcome = commit_records(
        Path(tree.path), [target], f"chore(ops): {instance} goes ahead of PR #{before}", quiet=True
    )
    if not (outcome.committed or outcome.unchanged):
        raise StageFailed(f"the skip was not committed: {outcome.reason}", code=2)
    push_placement(gate, tree, co)
