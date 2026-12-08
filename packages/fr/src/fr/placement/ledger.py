"""The ledger root: what is recorded for a feature after it merged (spec
2026-12-03-metadata-off-product-branch R6, §B).

A merged feature's own root (`features/<feature-id>/`) stays frozen at its merge. A status
change recorded later (a walk, a gate pass, an issue link) is written to
`ledger/<feature-id>/` on the placement branch (`fr` under quiet, the tracking branch under
stealth), committed and pushed at once. The fold reads it after the feature's frozen
fragments (`fr.acceptance.fold`).

- `target` decides whether a `--feature <spec-slug>` write goes there: the slug names a
  merged feature that is not the caller's own unmerged one. A slug that names another
  feature that has not merged is refused, naming the command on that feature's branch.
- `commit` commits and pushes the written files under the placement's lock.

Pure of the CLI: no `typer`, no console. A refusal is a `SettingsError`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths
from fr.settings import SettingsError


class LedgerRefused(SettingsError):  # noqa: N818 - reads as the state it names
    """A ledger write that may not happen: nothing was written."""


@dataclass(frozen=True)
class LedgerTarget:
    """A merged feature whose ledger root a write goes to."""

    space: paths.ArtifactSpace
    feature: str
    """The feature id (`feat__a`)."""
    branch: str | None

    @property
    def root(self) -> Path:
        return paths.ledger_root(self.space, self.feature)


def _features_of_slug(repo_root: Path, slug: str) -> dict[str, str | None]:
    """Feature id -> its branch, for every feature at the placement ref whose fragments or
    specs carry *slug*: the fragment `<slug>.yaml` or a spec `<slug>[-design].md`."""
    from fr.artifacts.view import view_for

    view = view_for(repo_root)
    try:
        frags = view.every("acceptance-fragment")
        specs = view.every("spec")
        owners = {f.id: f.branch for f in view.features()}
    except SettingsError as e:  # ViewUnreachable among them: never "no feature" (p4-r8)
        raise LedgerRefused(
            f"cannot tell which feature {slug} is: the {view.placement} placement's ref "
            f"{view.ref or '(none)'} cannot be read ({e}), so nothing was written"
        ) from e
    names = {f"{slug}.md", f"{slug}-design.md"}
    found = {fid for fid, files in frags.items() if f"{slug}.yaml" in files}
    found |= {fid for fid, files in specs.items() if names & set(files)}
    return {fid: owners.get(fid) for fid in sorted(found)}


def target(repo_root: Path, slug: str | None) -> LedgerTarget | None:
    """The ledger root a status change for feature *slug* goes to, or None (it goes to the
    caller's own feature root, as before R6). Under `repo` always None."""
    if slug is None or paths.outside_repo(repo_root) is None:
        return None
    space = paths.space_for(repo_root)
    owners = _features_of_slug(repo_root, slug)
    others = {fid: b for fid, b in owners.items() if fid != space.feature}
    if not others:
        return None
    from fr.placement.merged import forge_for, merged_features

    view = merged_features(space, repo_root)
    merged = [fid for fid in others if view.get(fid) is not None]
    if not merged and others:
        forge, _ = forge_for(repo_root)
        if forge is not None:
            view = merged_features(space, repo_root, forge=forge)
            merged = [fid for fid in others if view.get(fid) is not None]
    if merged:
        fid = merged[0]
        return LedgerTarget(space, fid, others[fid])
    fid, branch = next(iter(others.items()))
    raise LedgerRefused(
        f"feature {slug} ({fid}) has not merged, so a status change for it is no ledger "
        f"entry: run `fr acceptance set-status ... --feature {slug}` on its own branch "
        f"{branch or '(unknown)'}, where it is a pending amendment of that feature (R6)"
    )


def commit(repo_root: Path, files: Sequence[Path], message: str) -> str | None:
    """Commit *files* (all below one ledger root) on the placement branch and push it; the
    commit's sha. Raises `LedgerRefused` when it did not land; the files are put back."""
    space = paths.space_for(repo_root)
    written = list(files)
    if space.placement == paths.STEALTH:
        return commit_stealth(repo_root, space, written, message, LedgerRefused, "ledger write")
    return _commit_quiet(repo_root, space.root, written, message)


def commit_stealth(
    repo_root: Path,
    space: paths.ArtifactSpace,
    written: Sequence[Path],
    message: str,
    refused: type[SettingsError],
    what: str,
) -> str | None:
    """Commit *written* in the stealth tracking worktree and push it compare-and-swap to the
    tracking ref; the commit's sha. Raises *refused* (the files put back) when it did not
    land; *what* names the write in that message."""
    from fr.artifacts.commit import CommitOutcome, StealthPushError, commit_paths
    from fr.placement import stealth

    written = list(written)
    found = stealth.marker_tracking(repo_root)
    if found is None:
        raise refused("placement stealth: no tracking ref is recorded")
    wt = stealth.tracking_root(space)

    def tracking(w: Path, todo: Sequence[Path], msg: str) -> CommitOutcome:
        return commit_paths(w, todo, msg, tracking_branch=True)

    try:
        outcome = stealth.commit_and_push(
            found[0], wt, written, message, tracking,
            target_remote=stealth.origin_url(repo_root), target_root=repo_root,
        )  # fmt: skip
    except StealthPushError as e:
        raise refused(str(e)) from e
    except SettingsError as e:
        stealth.restore_files(wt, written)
        raise refused(str(e)) from e
    if not outcome.committed:
        stealth.restore_files(wt, written)
        raise refused(f"the {what} was not committed: {outcome.reason}")
    return outcome.sha


def _commit_quiet(repo_root: Path, fr_root: Path, written: list[Path], message: str) -> str | None:
    from fr.artifacts.commit import commit_paths
    from fr.git_policy.push import PushRefusedError, atomic_push
    from fr.placement import stealth
    from fr.placement.quiet import QUIET_BRANCH, fr_worktree_lock, fr_worktree_problem

    try:
        with fr_worktree_lock(fr_root):
            problem = fr_worktree_problem(fr_root, dirty=False)
            if problem is not None:
                stealth.restore_files(fr_root, written)
                raise LedgerRefused(problem)
            outcome = commit_paths(fr_root, written, message)
    except LedgerRefused:
        raise
    except SettingsError as e:
        stealth.restore_files(fr_root, written)
        raise LedgerRefused(str(e)) from e
    if not outcome.committed:
        stealth.restore_files(fr_root, written)
        raise LedgerRefused(f"the ledger write was not committed: {outcome.reason}")
    try:
        atomic_push(repo_root, fr_root, "origin", QUIET_BRANCH, code=False)
    except PushRefusedError as e:
        raise LedgerRefused(
            f"recorded on the local `{QUIET_BRANCH}` branch, but its push was refused: {e}; "
            "run `fr push` to retry"
        ) from e
    return outcome.sha


__all__ = ["LedgerRefused", "LedgerTarget", "commit", "commit_stealth", "target"]
