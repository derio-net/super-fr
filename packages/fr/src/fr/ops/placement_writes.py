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

if TYPE_CHECKING:
    from fr.ops.gate import Gate, OpsTree
    from fr.ops.placement import ArtifactCheckout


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


def _fragment_dirs(co: ArtifactCheckout) -> list[str]:
    """Every feature's acceptance fragments directory in *co* (relative to its toplevel):
    the pin's walks are read from all of them (`fr.ops.placement._pin_walks`)."""
    from fr.acceptance.fragment import FRAGMENTS_DIR

    features = co.toplevel / co.features_rel
    if not features.is_dir():
        return []
    return [
        f"{co.features_rel}/{d.name}/{FRAGMENTS_DIR.as_posix()}"
        for d in sorted(features.iterdir())
        if d.is_dir()
    ]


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
                | {f for d in _fragment_dirs(co) for f in co.uncommitted(d)}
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
    or spec journal (live or archived), or an acceptance fragment of the feature."""
    from fr.acceptance.fragment import FRAGMENTS_DIR
    from fr.ops.gate import _spec_slug
    from fr.ops.placement import journal_rels

    t = gate.target
    slug = _spec_slug(t.run)
    journals = {
        *journal_rels(co, "plan", t.slug),
        *(journal_rels(co, "spec", slug) if slug else ()),
    }
    fragments = f"{co.feature_rel}/{FRAGMENTS_DIR.as_posix()}/"
    rest = path.removeprefix(fragments)
    return path in journals or (rest != path and "/" not in rest and rest.endswith(".yaml"))


def commit_evidence(gate: Gate, tree: OpsTree, co: ArtifactCheckout, message: str) -> None:
    """Commit the stage's own uncommitted files in the run's feature root (`stage_owned`)
    under *message*, through the placement's own commit (R14); nothing when there is none.
    Any other uncommitted file there refuses (exit 2), named, and nothing is committed. A
    commit the seam refuses (a refusal, or a stealth push the tracking repo did not take)
    refuses (exit 2)."""
    from fr.artifacts import commit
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
    outcome = commit.commit_paths(Path(tree.path), [co.toplevel / f for f in files], message)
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
    from fr.artifacts.paths import ARTIFACT_ROOT
    from fr.git import git_answer
    from fr.ops.gate import _spec_slug

    if paths.outside_repo(root) is not None:
        return []
    if any(
        git_answer(root, "rev-parse", "--verify", "--quiet", ref).returncode == 0
        for ref in ("MERGE_HEAD", "REBASE_HEAD", "CHERRY_PICK_HEAD")
    ):
        return []
    t = gate.target
    journals = [("plans", t.slug), ("specs", _spec_slug(t.run))]
    rels = [
        f"{ARTIFACT_ROOT}/{base}/{scope}/{slug}.md"
        for base in ("journals", "implemented/journals")
        for scope, slug in journals
        if slug
    ]
    fragments = sorted(paths.below(root, "acceptance-fragment").glob("*.yaml"))
    rels += [f.relative_to(root).as_posix() for f in fragments]
    return [rel for rel in rels if (root / rel).is_file()]


def keep_partial(gate: Gate, message: str) -> None:
    """Commit the stage's own evidence so far, pushing nothing: before a step that needs a
    clean tree, and when a stage stops part-way (the next run's clean-start check under
    quiet and stealth, its rebase under `repo`, gh#1978, gh#1990). Best effort, its
    workspace lookup included (lens l-errors-r2): a failure is said, and the stop or the
    result it follows stands."""
    from fr.ops.gate import StageFailed
    from fr.ops.placement import artifact_checkout

    try:
        co = artifact_checkout(gate)
        tree = gate.host.workspace(gate.branch)
        if tree is None:
            return
        if co is not None:
            commit_evidence(gate, tree, co, message)
        elif rels := repo_records(gate, Path(tree.path)):
            tree.commit_paths(rels, message)
    except Exception as exc:  # noqa: BLE001 — the stop it follows is the failure reported
        why = exc.why if isinstance(exc, StageFailed) else exc
        gate.say(f"the stage's evidence so far was not committed: {why}")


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
