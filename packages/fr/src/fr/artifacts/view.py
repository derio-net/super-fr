"""The one reader of an artifact that is not the caller's own working copy (spec
2026-12-03-metadata-off-product-branch R1).

A view reads git objects at a ref and needs no worktree:

- `repo`: the product's default ref (`refs/remotes/origin/<default>`), no prefix;
- quiet: the product clone's `refs/remotes/origin/fr`, below `features/`;
- stealth: the tracking clone's remote ref, below `<target-dir>/features/`.

A caller names a feature by its branch (`paths.checked_feature_id`). Pure: no `typer`, no
console, no `fr.commands`, no `fr.triage`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths


@dataclass(frozen=True)
class ArtifactView:
    """Where another feature's artifacts are read: the placement, the git repository that
    holds them, the ref, and the directory feature roots sit in below the ref's tree."""

    placement: str
    repo: Path
    ref: str | None
    prefix: str

    def _sha(self) -> str | None:
        from fr.git import git_answer

        if self.ref is None:
            return None
        done = git_answer(self.repo, "rev-parse", "--verify", "--quiet", f"{self.ref}^{{commit}}")
        return done.stdout.strip() or None if done.returncode == 0 else None

    def _kind_path(self, kind: str, branch: str) -> str:
        rel = paths.KIND_DIRS[kind]
        if not self.prefix:
            return rel
        return f"{self.prefix}/{paths.checked_feature_id(branch)}/{rel}"

    def show(self, kind: str, name: str, *, branch: str, commit: str | None = None) -> str | None:
        """*name* below *kind*'s directory of *branch*'s feature, or None when absent."""
        from fr.settings.load import show_at_commit

        sha = commit or self._sha()
        if sha is None:
            return None
        return show_at_commit(self.repo, sha, f"{self._kind_path(kind, branch)}/{name}")


def view_for(repo_root: Path) -> ArtifactView:
    """The view of the checkout at *repo_root*. Reads the placement without creating
    anything (`paths.outside_repo`)."""
    root = Path(repo_root)
    if paths.outside_repo(root) == paths.QUIET:
        return ArtifactView(paths.QUIET, root, paths.MEMORY_REF, paths.FEATURES_DIR)
    from fr.placement.merged import default_ref

    ref, _ = default_ref(root)
    return ArtifactView(paths.REPO, root, ref, "")
