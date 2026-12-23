"""Whether a feature is live, landed or waiting: the one rule quiet plan discovery and the
listing of ready tickets share (spec 2026-12-batch-ready-tickets R4)."""

from __future__ import annotations

from collections.abc import Iterable
from functools import cached_property
from pathlib import Path
from typing import Literal, Protocol

from fr.artifacts import paths
from fr.artifacts.feature_kind import FeatureFile, FeatureFileError, parse_feature
from fr.ghclient import UnsupportedForgeOperation
from fr.hostclient import FORGE_ERRORS
from fr.placement.merged import MergedPr, MergedView, merged_features
from fr.placement.view import PlacementView
from fr.settings import SettingsError

State = Literal["live", "landed", "waiting"]

_HISTORY_READ_FAILURES: tuple[type[Exception], ...] = (
    *FORGE_ERRORS,
    UnsupportedForgeOperation,
    RuntimeError,
    OSError,
    ValueError,
    TypeError,
    KeyError,
)
"""What a failed forge merge-history read raises, on any backend."""


class MergedPrs(Protocol):
    """The forge read a claim's merge needs: a head branch's merged pull requests, all of them
    (*strict*) or a refusal (`fr.placement.merged.ClientMergedPrs`)."""

    def merged_prs(self, branch: str, *, strict: bool = ...) -> list[MergedPr]: ...


class ForgeHistoryError(SettingsError):
    """The forge could not say whether a claimed branch merged: a forge read failed, no
    pushed input is stale."""


def unclaimed(claim: FeatureFile) -> bool:
    """A feature pushed with no claim yet: it waits for `fr run adopt`."""
    return not claim.branch and not claim.base and not claim.heads and not claim.fork


class LiveFeatures:
    """The features of one placement view (quiet's `origin/fr`, a stealth tracking branch),
    judged against the product's default ref. Every answer raises rather than guess."""

    def __init__(self, view: PlacementView) -> None:
        self.view = view
        self.layout = view.layout()
        self.where = "origin/fr" if view.placement == paths.QUIET else view.ref or "tracking"
        self._claims: dict[str, list[str]] = {}

    @cached_property
    def graph(self) -> MergedView:
        """The default branch's merge graph, whole: a shallow or unread history refuses."""
        from fr.placement.refhistory import whole

        whole(self.view.product, f"{self.where} dispatch")
        graph = merged_features(self.layout, self.view.product, strict_refs=True)
        if not graph.ref or not graph.index:
            raise SettingsError(f"{self.where}: cannot read default history: {graph.notices}")
        return graph

    def read(self, features: Iterable[str]) -> None:
        """Read the claim history of every one of *features* still unmerged, in one go."""
        wanted = set(features).intersection(self.graph.unmerged) - self._claims.keys()
        if wanted:
            found = self.layout.versions(wanted, "feature")
            for fid, groups in found.items():
                self._claims[fid] = [v for group in groups.values() for v in group]

    def waits(self, fid: str) -> bool:
        """Whether the unmerged *fid* is pushed with no claim yet."""
        entry = self.layout.index.entries.get(fid)
        self.read([fid])
        if entry is None or not entry.file or fid not in self._claims:
            why = "; ".join(entry.problems) if entry is not None else ""
            raise SettingsError(f"{self.where}: {fid}: {why or 'missing feature history'}")
        return not entry.merged and unclaimed(entry.file)

    def state(self, fid: str, merged_prs: MergedPrs) -> State:
        """*fid* is live while a branch claims it and it has not merged, which *merged_prs*
        (the forge of the feature's own repository) also answers for a squash merge."""
        if fid not in self.graph.unmerged:
            return "landed"
        if self.waits(fid):
            return "waiting"
        return "landed" if self._landed(fid, merged_prs) else "live"

    def _landed(self, fid: str, forge: MergedPrs) -> bool:
        """Each historical claim keeps its own base. A takeover is safe only if none landed."""
        graph, where = self.graph, self.where
        branches: dict[str, set[str]] = {}
        for text in dict.fromkeys(self._claims[fid]):
            try:
                claim = parse_feature(text, fid)
            except FeatureFileError as e:
                raise SettingsError(f"{where}: unreadable claim: {e}") from e
            if unclaimed(claim):
                continue
            if not claim.branch or claim.fork or not claim.base or claim.base not in graph.entered:
                raise SettingsError(f"{where}: {fid}: cannot establish live branch and base")
            if graph.ref and claim.branch == graph.ref.split("/", 3)[-1]:
                raise SettingsError(f"{where}: {fid} names the default branch")
            if graph.landed(claim.base, [*claim.heads, *graph.live(claim.branch)], ()) is not None:
                return True
            branches.setdefault(claim.branch, set()).add(claim.base)
        for branch, bases in branches.items():
            try:
                prs = forge.merged_prs(branch, strict=True)
            except _HISTORY_READ_FAILURES as e:
                raise ForgeHistoryError(
                    f"{where}: {fid}: unreadable forge merge history: {e}"
                ) from e
            commits = [pr.merge_commit for pr in prs]
            if any(c not in graph.index for c in commits):
                raise SettingsError(
                    f"{where}: {fid}: merge absent from {graph.ref}; fetch and retry"
                )
            if any(graph.landed(base, commits, ()) is not None for base in bases):
                return True
        return False


def landed_on_default(root: Path, runs: Iterable[tuple[str, str]]) -> set[tuple[str, str]]:
    """Under `repo`, those of *runs* (id, branch) whose cursor the default ref holds, live or
    archived, below either artifact root, naming the same id and the same branch: one listing
    and one read."""
    import yaml

    from fr.artifacts.layout import repo_rels
    from fr.artifacts.view import _git, _objects
    from fr.placement.merged import default_ref
    from fr.yamlio import load_foreign

    ref, why = default_ref(root)
    if ref is None:
        raise SettingsError(why or "no default ref")
    asked = set(runs)
    tops = [top for kind in ("run", "run-archived") for top in repo_rels(kind)]
    wanted = {f"{top}/{run}.yaml": run for run, _ in asked for top in tops}
    listing = _git(root, ["ls-tree", "-r", "--name-only", "-z", ref, "--", *tops])
    held = [n for n in listing.decode("utf-8", "surrogateescape").split("\0") if n in wanted]
    landed = set()
    for rel, got in zip(held, _objects(root, [f"{ref}:{rel}" for rel in held]), strict=True):
        try:
            text = got[2].decode("utf-8", "surrogateescape") if got is not None else ""
            data = load_foreign(text)
        except yaml.YAMLError:
            continue
        if isinstance(data, dict) and data.get("run") == wanted[rel]:
            landed.add((wanted[rel], str(data.get("branch"))))
    return landed & asked
