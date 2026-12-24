"""The ledger: what is recorded for a feature after it merged (spec
2026-12-03-metadata-off-product-branch R6, §B; 2026-12-12-fr-branch-layout R5).

A merged feature's own files stay frozen at its merge. A status change recorded later (a
walk, a gate pass, an issue link) is written to its `after-merge/` directory on the
placement branch (`fr` under quiet, the tracking branch under stealth), committed and pushed at
once. The fold reads it after the feature's frozen fragments (`fr.acceptance.fold`).

- `target` decides whether a `--feature <spec-slug>` write goes there: the slug names a
  merged feature that is not the caller's own unmerged one. A slug that names another
  feature that has not merged is refused, naming the command on that feature's branch.
- `commit` commits and pushes the written files under the placement's lock.

Pure of the CLI: no `typer`, no console. A refusal is a `SettingsError`.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.layout import layout_for, layout_of
from fr.settings import SettingsError


class LedgerRefused(SettingsError):  # noqa: N818 - reads as the state it names
    """A ledger write that may not happen: nothing was written."""


class LedgerPushPending(LedgerRefused):  # noqa: N818 - reads as the state it names
    """The ledger write is committed on the local placement branch and only its push was
    refused (l-errors-r1): the commit stays, and `fr push` sends it. Not a refusal of the
    write: the caller reports it recorded, with the push pending."""

    def __init__(self, message: str, *, sha: str | None) -> None:
        super().__init__(message)
        self.sha = sha


@dataclass(frozen=True)
class LedgerTarget:
    """A merged feature whose `after-merge/` directory a write goes to."""

    space: paths.ArtifactSpace
    feature: str
    """The feature id (`2026-12-widget`)."""
    branch: str | None

    @property
    def root(self) -> Path:
        return layout_of(self.space).record_dir(self.feature)


def _features_of_slug(repo_root: Path, slug: str) -> dict[str, str | None]:
    """Feature id -> its branch, for every feature at the placement ref whose fragments or
    specs carry *slug*: the fragment `<slug>.yaml` or a spec `<slug>[-design].md`."""
    from fr.artifacts.view import view_for
    from fr.placement.view import PlacementView

    view = view_for(repo_root)
    assert isinstance(view, PlacementView)  # noqa: S101 — the only view outside `repo`
    try:
        found = view.find("spec", slug) or view.find("acceptance-fragment", slug)
        owners = {f.id: f.branch for f in view.features()}
    except paths.AmbiguousArtifactError as e:
        raise LedgerRefused(f"{e}: nothing was written") from e
    except SettingsError as e:  # ViewUnreachable among them: never "no feature" (p4-r8)
        raise LedgerRefused(
            f"cannot tell which feature {slug} is: the {view.placement} placement's ref "
            f"{view.ref or '(none)'} cannot be read ({e}), so nothing was written"
        ) from e
    return {found[0]: owners.get(found[0])} if found is not None else {}


def known_merged(repo_root: Path, feature: str | None = None) -> bool:
    """Whether *feature* (the checkout's own, unless one is named) is known to have merged,
    without asking the forge: its merge is recorded, or git finds it on the default ref."""
    layout = layout_for(repo_root, read_only=True)
    own = feature or layout.own
    if layout.placement == paths.REPO or own is None:
        return False
    if any(f.id == own and f.records is not None for f in layout.features()):
        return True
    from fr.placement.merged import merged_features

    return merged_features(paths.read_space(repo_root), repo_root).get(own) is not None


def own_merged(repo_root: Path) -> LedgerTarget | None:
    """The `after-merge/` directory of the feature the checkout at *repo_root* writes, once that
    feature has merged (spec 2026-12-03 R6, R8a, review p8-r3): its own root is frozen at the
    merge, so what a walker or the operator records for it afterwards (a Test Plan outcome, a walk)
    goes there. None under `repo`, for a checkout that writes no feature, and while the feature has
    not merged. `LedgerRefused` naming the cause when that cannot be told: git finds no merge and
    the forge, which alone finds a squash merge, could not be read (R3, l-errors-r3). Unknown is
    never "not merged"."""
    if paths.outside_repo(repo_root) is None:
        return None
    space = paths.space_for(repo_root)
    if space.feature is None:
        return None
    from fr.placement.quiet import owner_of

    branch = owner_of(space.root, space.feature)
    shown = branch or space.feature
    if merged_or_unknown(repo_root, space, [space.feature], shown, branch=branch) == []:
        return None
    return LedgerTarget(space, space.feature, branch)


class FeatureUntold(LedgerRefused):  # noqa: N818 - reads as the state it names
    """Which feature a pull request merged cannot be told: *features* are the candidates."""

    def __init__(self, pr: int, branch: str, features: tuple[str, ...], *, several: bool) -> None:
        self.features = features
        named = ", ".join(features)
        super().__init__(
            f"which feature PR #{pr} of {branch!r} merged cannot be told: "
            + (f"{named} all may be" if several else f"{named} merged through another one")
        )


def feature_of_pr(repo_root: Path, pr: int, branch: str, shas: Iterable[str]) -> str | None:
    """The id of the feature that the merged PR *pr* of *branch* delivered (gh#2214), or None
    when no feature is that PR's. `FeatureUntold` when it cannot be told: a record is never
    filed under a guess, nor under a new directory.

    Among the features of the branch it is the one that knows the PR: its number, or a commit of
    *shas* (the PR's merge commit and its merged head) in the merge records or recorded heads,
    or the merge git finds while nothing is recorded. Else it is the only one that knows of no
    other PR. A record whose head is its merge says nothing against one: a conversion or a late
    close-out wrote the default branch's commit of that moment, often another PR's merge. What
    the branch points at now is no evidence: every feature of a branch used again has it.

    With no feature of the branch, it is the one whose record names the PR, or its merged head."""
    from fr.placement.merged import merged_features, parse_cache

    layout = layout_for(repo_root)
    asked = {s for s in shas if s}
    view = merged_features(layout, repo_root)
    mine, matched, open_, elsewhere = [], [], [], []
    for feature in layout.features():
        records, _ = parse_cache(feature.records or "")
        merges = {r.merged for r in records}
        # what only this feature's own pull request can have given it
        heads = {h for h in (*feature.heads, *(r.head for r in records)) if h} - merges
        named = pr in {r.pr for r in records} or bool(heads & asked)
        if not branch or feature.branch != branch:
            elsewhere += [feature.id] if named else []
            continue
        mine.append(feature.id)
        entered = view.get(feature.id) if feature.records is None else None
        if named or (merges | ({entered.sha} if entered is not None else set())) & asked:
            matched.append(feature.id)
        elif entered is None and not (heads and records) and not any(r.pr for r in records):
            open_.append(feature.id)
    found = (matched or open_) if mine else elsewhere
    if len(found) == 1:
        return found[0]
    if not found and not mine:
        return None
    raise FeatureUntold(pr, branch, tuple(found or mine), several=bool(found))


def with_unpushed(repo_root: Path, fragment: Path) -> str | None:
    """The pushed text of the after-merge *fragment* followed by the amendments that only this
    checkout holds: ones committed whose push never happened. None when there is none. A writer
    counts them (gh#2214): both go out with the next push, so a second amendment that named the
    pushed revision would name the same base as the first and leave the row contested."""
    from fr.acceptance.edit import append_amendment
    from fr.acceptance.fragment import parse_fragment
    from fr.artifacts.clean_layout import CleanLayout
    from fr.artifacts.view import _cat_each

    layout = layout_for(repo_root)
    if not isinstance(layout, CleanLayout) or not fragment.is_file():
        return None
    here, name = fragment.read_text(encoding="utf-8"), layout.name_of(fragment)
    repo, tip, base = layout._commit()
    at = (tip, f"{base}/{name}" if base else name)
    pushed = _cat_each(repo, [at]).get(at)
    if pushed is None:
        return here if parse_fragment(here, source=name).amendments else None
    there = list(parse_fragment(pushed, source=name).amendments)
    text = pushed
    for amendment in parse_fragment(here, source=name).amendments:
        if amendment in there:
            there.remove(amendment)
        else:
            text = append_amendment(text, amendment)
    return text if text != pushed else None


def target(repo_root: Path, slug: str | None) -> LedgerTarget | None:
    """The `after-merge/` directory a status change for feature *slug* goes to, or None (it goes to
    the caller's own feature root, as before R6). Under `repo` always None. The caller's own
    feature goes there too once it has merged (`own_merged`, review p8-r3)."""
    if slug is None or paths.outside_repo(repo_root) is None:
        return None
    space = paths.space_for(repo_root)
    owners = _features_of_slug(repo_root, slug)
    others = {fid: b for fid, b in owners.items() if fid != space.feature}
    if not others:
        return own_merged(repo_root) if space.feature in owners else None
    fid, branch = next(iter(others.items()))
    own = (
        f"run `fr acceptance set-status ... --feature {slug}` on its own branch "
        f"{branch or '(unknown)'}, where it is a pending amendment of that feature (R6)"
    )
    merged = merged_or_unknown(
        repo_root, space, list(others), f"feature {slug} (branch {branch or '(unknown)'})",
        branch=branch, unmerged=f"If it has not merged, {own}",
    )  # fmt: skip
    if merged:
        fid = merged[0]
        return LedgerTarget(space, fid, others[fid])
    raise LedgerRefused(
        f"feature {slug} ({fid}) has not merged, so a status change for it is no ledger "
        f"entry: {own}"
    )


def merged_or_unknown(
    repo_root: Path,
    space: paths.ArtifactSpace,
    fids: list[str],
    name: str,
    *,
    branch: str | None = None,
    unmerged: str = "",
) -> list[str]:
    """The features of *fids* that have merged, read by git and, when git finds none, by
    the forge (a squash or rebase merge is found only there). `LedgerRefused` when git
    finds none and the forge could not be read: whether *name* merged is unknown, and
    unknown is no answer either way (R3, l-errors-r3). A repo whose origin names no forge
    at all (`NO_FORGE`) has nothing besides git that could record a merge, so there git
    finding none is the answer. The refusal names *branch* and, as
    *unmerged*, what to do if the feature has in fact not merged."""
    from fr.placement.merged import NO_FORGE, forge_for, merged_features

    view = merged_features(space, repo_root)
    merged = [fid for fid in fids if view.get(fid) is not None]
    if merged:
        return merged
    on = view.ref or "the default ref"
    then = f" {unmerged}" if unmerged else ""
    forge, why = forge_for(repo_root)
    if forge is None and why == NO_FORGE:
        return []
    if forge is None:
        raise LedgerRefused(
            f"cannot tell whether {name} has merged: git finds no merge of "
            f"{branch or 'it'} on {on}, and the forge, which alone finds a squash merge, "
            f"was {why}; nothing was written. Make the forge readable and retry.{then}"
        )
    view = merged_features(space, repo_root, forge=forge)
    if view.forge != "read":
        raise LedgerRefused(
            f"cannot tell whether {name} has merged: git finds no merge of "
            f"{branch or 'it'} on {on}, and the forge was {view.forge}; nothing was "
            f"written. Retry once the forge can be read.{then}"
        )
    return [fid for fid in fids if view.get(fid) is not None]


def commit(repo_root: Path, files: Sequence[Path], message: str) -> str | None:
    """Commit *files* (all below one `after-merge/` directory) on the placement branch and push it;
    the commit's sha. Raises `LedgerRefused` when it did not land; the files are put back."""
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
        raise LedgerPushPending(
            f"recorded on the local `{QUIET_BRANCH}` branch, but its push was refused: {e}; "
            "run `fr push` to send it",
            sha=outcome.sha,
        ) from e
    return outcome.sha


__all__ = [
    "FeatureUntold",
    "LedgerPushPending",
    "LedgerRefused",
    "LedgerTarget",
    "commit",
    "commit_stealth",
    "feature_of_pr",
    "known_merged",
    "merged_or_unknown",
    "own_merged",
    "target",
]
