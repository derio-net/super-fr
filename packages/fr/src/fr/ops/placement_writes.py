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

import shlex
from pathlib import Path
from typing import TYPE_CHECKING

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


def keep_partial(gate: Gate, message: str) -> None:
    """A stage that stopped part-way leaves its own evidence committed under quiet and
    stealth, as the next run's clean-start check needs; best effort, its workspace lookup
    included (lens l-errors-r2): a failure is said, and the stop or the result it follows
    stands."""
    from fr.ops.gate import StageFailed
    from fr.ops.placement import artifact_checkout

    try:
        co = artifact_checkout(gate)
        tree = gate.host.workspace(gate.branch) if co is not None else None
        if co is None or tree is None:
            return
        commit_evidence(gate, tree, co, message)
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


def archive_record(gate: Gate, tree: OpsTree, co: ArtifactCheckout, scope: str) -> list[str]:
    """The last walker's close-out under quiet and stealth (spec
    2026-12-03-metadata-off-product-branch R8, R8a): the evidence committed and pushed
    first, because the close-out reads it at the placement ref, then `fr closeout feature`
    in the workspace, which checks every Test Plan outcome, files the out-of-scope
    findings, appends the close-out's own `merged.yaml` record and pushes the placement
    branch once. No housekeeping PR, and nothing of the product workspace's branch is
    pushed. A held close-out (exit 1) returns its reasons as `held:` lines, nothing
    recorded, so a rerun closes out again; any other failure is the stage's."""
    from fr.ops.gate import StageFailed, push_branch

    t = gate.target
    commit_evidence(gate, tree, co, f"chore({scope}): {t.slug} evidence before the close-out")
    push_branch(gate, tree)
    argv = ["closeout", "feature", "--feature", t.feature_branch]
    code, out = tree.fr(argv)
    if out.strip():
        gate.say(out.rstrip())
    if code == 1:
        reasons = [ln.strip()[2:] for ln in out.splitlines() if ln.strip().startswith("- ")]
        return [f"held: {r}" for r in reasons] or ["held: `fr closeout feature` held it"]
    if code != 0:
        raise StageFailed(f"`fr {shlex.join(argv)}` exited {code}")
    gate.say(
        f"no housekeeping PR under placement {t.placement}: the evidence and the close-out "
        "are on the artifact branch"
    )
    return []
