"""Runner inputs are the real files of one fetched quiet feature, never a cursor."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

from fr.artifacts import paths
from fr.artifacts.clean_layout import feature_at, unlinked
from fr.artifacts.feature_kind import FeatureFileError, parse_feature
from fr.artifacts.layout import id_of_rel, repo_rel
from fr.artifacts.view import _git
from fr.gh import GhError
from fr.ghclient import GhClient, UnsupportedForgeOperation
from fr.parser import DispatchSnapshot, Plan, PlanSchemaError, parse_folder
from fr.placement.merged import ClientMergedPrs, MergedView, merged_features
from fr.placement.view import PlacementView
from fr.settings import SettingsError


def _compare(top: Path, source: DispatchSnapshot) -> None:
    """An explicit authoring folder must be exactly the input a bridge will get."""
    directory = unlinked(top, top / source.directory)
    spec = unlinked(top, top / source.spec)
    if not spec.is_file() or spec.read_bytes() != source.spec_text.encode():
        raise SettingsError(f"{spec} differs from origin/fr; push fr first")
    seen = set()
    for here, dirs, names in os.walk(directory, onerror=_unreadable):
        for name in dirs:
            unlinked(top, Path(here) / name)
        for name in names:
            path = unlinked(top, Path(here) / name)
            key = path.relative_to(directory).as_posix()
            if (
                key not in source.files
                or not path.is_file()
                or path.read_bytes() != source.files[key].encode()
            ):
                raise SettingsError(f"{path} differs from origin/fr; push fr first")
            seen.add(key)
    if missing := source.files.keys() - seen:
        raise SettingsError(f"{directory} lacks {sorted(missing)} present on origin/fr")


def _unreadable(e: OSError) -> None:
    raise e


def require_current(repo: Path) -> None:
    """Compare with the remote without fetching, writing refs or trusting stale HEAD."""
    lines = (
        _git(
            repo,
            ["ls-remote", "--symref", "origin", "HEAD", "refs/heads/fr", "refs/heads/fr-config"],
        )
        .decode()
        .splitlines()
    )
    remote = {name: value for value, name in (line.split("\t") for line in lines)}
    default = _git(repo, ["symbolic-ref", "refs/remotes/origin/HEAD"]).decode().strip()
    refs = ["HEAD", "fr", "fr-config"]
    local = (
        _git(repo, ["rev-parse", *(f"refs/remotes/origin/{r}" for r in refs)]).decode().splitlines()
    )
    branch = default.removeprefix("refs/remotes/origin/")
    if (
        remote.get("HEAD") != local[0]
        or f"ref: refs/heads/{branch}\tHEAD" not in lines
        or any(remote.get(f"refs/heads/{r}") != sha for r, sha in zip(refs[1:], local[1:]))
    ):
        raise SettingsError("stale default, fr or fr-config; git fetch origin and retry")


def _landed(graph: MergedView, forge: ClientMergedPrs, fid: str, versions: list[str]) -> bool:
    """Each historical claim keeps its own base. A takeover is safe only if none landed."""
    branches: dict[str, set[str]] = {}
    for text in dict.fromkeys(versions):
        try:
            claim = parse_feature(text, fid)
        except FeatureFileError as e:
            raise SettingsError(f"origin/fr: unreadable claim: {e}") from e
        if not claim.branch and not claim.base and not claim.heads and not claim.fork:
            continue
        if not claim.branch or claim.fork or not claim.base or claim.base not in graph.entered:
            raise SettingsError(f"origin/fr: {fid}: cannot establish live branch and base")
        if graph.ref and claim.branch == graph.ref.split("/", 3)[-1]:
            raise SettingsError(f"origin/fr: {fid} names the default branch")
        if graph.landed(claim.base, [*claim.heads, *graph.live(claim.branch)], ()) is not None:
            return True
        branches.setdefault(claim.branch, set()).add(claim.base)
    for branch, bases in branches.items():
        try:
            prs = forge.merged_prs(branch, strict=True)
        except (
            GhError,
            UnsupportedForgeOperation,
            RuntimeError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
        ) as e:
            raise SettingsError(f"origin/fr: {fid}: unreadable forge merge history: {e}") from e
        commits = [pr.merge_commit for pr in prs]
        if any(c not in graph.index for c in commits):
            raise SettingsError(f"origin/fr: {fid}: merge absent from {graph.ref}; fetch and retry")
        if any(graph.landed(base, commits, ()) is not None for base in bases):
            return True
    return False


class QuietPlans:
    """One read of origin/fr shared by apply and discovery; no checkout of fr."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self.view = PlacementView(paths.QUIET, repo, paths.MEMORY_REF, "", repo)
        self.layout = self.view.layout()
        if self.layout.pushed != (repo, self.view.tip()):
            raise SettingsError(
                "origin/fr must be converted before dispatch; push the clean layout"
            )
        problems = self.layout.problems()
        if problems or self.layout.linked_out():
            raise SettingsError(
                f"origin/fr: invalid features: {problems or self.layout.linked_out()}"
            )

    def for_apply(self, gh: GhClient, requested: Path | None) -> list[Plan]:
        """A plan named by id or --all must not queue over unpublished author edits."""
        from fr.placement import quiet

        plans = self.live(gh, requested)
        top = quiet.worktree_path(self.repo)
        if (top / ".git").exists():
            quiet._check_owner(self.repo, top)
            if quiet.behind(top):
                raise SettingsError("local fr is behind origin/fr; fast-forward and retry")
            for plan in plans:
                assert plan.snapshot is not None
                _compare(top, plan.snapshot)
        return plans

    def live(self, gh: GhClient, requested: Path | None, *, repo: str | None = None) -> list[Plan]:
        """Refuse uncertainty before handing out even the first plan of a batch.

        Use the normal product merge graph. Check the forge afresh for every
        remaining branch: a cached miss cannot rule out a new squash merge.
        """
        from fr._hosts import origin_slug
        from fr.placement.refhistory import whole

        whole(self.repo, "origin/fr dispatch")
        graph = merged_features(self.layout, self.repo, strict_refs=True)
        if not graph.ref or not graph.index:
            raise SettingsError(f"origin/fr: cannot read default history: {graph.notices}")
        selected = self.plan(requested) if requested is not None else None
        if selected is None:
            directories = self.view.plan_directories()
        else:
            key = selected.repo_relative_dir.as_posix()
            home = self.layout.home_of(key)
            assert home is not None  # _read requires a live feature
            directories = {key: home.feature}
        product = origin_slug(self.repo) or repo
        pending = set(directories.values()).intersection(graph.unmerged)
        claims = self.layout.versions(pending, "feature") if pending else {}
        out: list[Plan] = []
        checked: dict[str, bool] = {}
        for directory, fid in directories.items():
            if fid not in pending:
                continue
            entry = self.layout.index.entries[fid]
            meta = entry.file
            if not meta or fid not in claims:
                raise SettingsError(f"origin/fr: {fid}: missing feature history")
            if (
                not meta.branch
                and not meta.base
                and not meta.heads
                and not meta.fork
                and not entry.merged
            ):
                if selected:
                    raise SettingsError(f"origin/fr: {fid}: waiting for fr run adopt")
                continue
            plan = selected
            if product:
                owner = product
            else:
                # A local bare origin has no forge slug. Never reuse another plan's tracker.
                plan = plan or self._read(directory, None)
                owner = plan.meta.target_repo
            if fid not in checked:
                versions = [v for group in claims[fid].values() for v in group]
                checked[fid] = _landed(graph, ClientMergedPrs(gh, owner), fid, versions)
            if checked[fid]:
                continue
            if entry.merged or not meta.branch or not meta.base:
                raise SettingsError(
                    f"origin/fr: {fid}: cannot establish live branch and base or merge history"
                )
            plan = plan or self._read(directory, None)
            assert plan.snapshot is not None
            out.append(replace(plan, snapshot=replace(plan.snapshot, product=owner)))
        if selected and not out:
            raise SettingsError(f"origin/fr: refusing already merged plan {requested}")
        return out

    def plan(self, requested: Path) -> Plan:
        """Resolve a physical directory, canonical id, old id or existing authoring path."""
        try:
            top = None
            if requested.exists() or requested.is_absolute():
                local = Path(os.path.abspath(requested))
                root = paths.plan_layout_root(local)
                placed = feature_at(root) if root is not None else None
                if placed is None:
                    raise SettingsError("not a feature plan folder")
                top = placed[0]
                directory = local.relative_to(top).as_posix()
            else:
                directory = requested.as_posix()
                if not self.layout.home_of(directory):
                    named = id_of_rel(directory)
                    name = named[1] if named and named[0] == "plan" else directory
                    directory = self.layout.name_of(self.layout.path("plan", name))
            return self._read(directory, top)
        except (SettingsError, OSError, PlanSchemaError) as e:
            raise SettingsError(f"origin/fr: {requested}: {e}") from e

    def _read(self, directory: str, top: Path | None) -> Plan:
        layout = self.layout
        home = layout.home_of(directory)
        found = layout.id_of(directory)
        if not home or home.after_merge or not found or found[0] != "plan":
            raise SettingsError("not a live plan folder")
        fid = home.feature
        if fid not in layout.index.entries:
            raise SettingsError(f"no pushed feature {fid}")
        spec = layout.name_of(layout.path("spec", fid))
        texts = self.view.dispatch_files([directory, spec])
        if spec not in texts:
            raise SettingsError(f"missing spec {spec}")
        spec_text = texts.pop(spec)
        files = {path.removeprefix(directory + "/"): text for path, text in texts.items()}
        parsed = parse_folder(layout.root / directory, files=files)
        if layout.name_of(layout.path("plan", parsed.meta.plan)) != directory:
            raise SettingsError(f"_meta.yaml: {parsed.meta.plan} belongs to another folder")
        declared = parsed.meta.spec or ""
        logical = id_of_rel(declared)
        name = logical[1] if logical and logical[0] == "spec" else declared.removesuffix(".md")
        if not name or layout.name_of(layout.path("spec", name)) != spec:
            raise SettingsError(f"_meta.yaml: {declared!r} does not name {spec}")
        if not parsed.phases:
            raise SettingsError("missing or misnumbered phase files")
        source = DispatchSnapshot(
            self.view.tip(),
            directory,
            MappingProxyType(files),
            spec,
            spec_text,
            parsed.meta.target_repo,
        )
        if top is not None:
            _compare(top, source)
        return replace(
            parsed, repo_root=self.repo, spec_path=repo_rel("spec", fid), snapshot=source
        )


def for_tick(plan: Plan, gh: GhClient) -> Plan:
    """Re-establish liveness before a tick can mutate the tracker.

    A caller may supply a directly parsed placement folder instead of using
    discovery. Never let a local folder bypass the pushed-snapshot check.
    """
    from fr.settings import require_forge

    placement = paths.outside_repo(plan.repo_root) if plan.repo_root else None
    if placement is None and not plan.snapshot and not plan.checkout_unnamed:
        root = paths.plan_layout_root(plan.dir)
        if not root or not feature_at(root):
            return plan
    if placement != paths.QUIET or plan.checkout_unnamed or not plan.repo_root:
        raise SettingsError("discover the plan in its quiet product checkout first")
    require_forge(plan.repo_root, "issues", "labels")
    require_current(plan.repo_root)
    requested = plan.repo_relative_dir if plan.snapshot else plan.dir
    owner = plan.snapshot.product if plan.snapshot else None
    (current,) = QuietPlans(plan.repo_root).live(gh, requested, repo=owner)
    if plan.snapshot is not None and current.snapshot != plan.snapshot:
        raise SettingsError("inputs changed since discovery; discover again")
    return current


def changed_inputs(repo: Path, source: DispatchSnapshot) -> list[str]:
    """Revalidate retained inputs if another fetch moved the tracking ref."""
    pushed = QuietPlans(repo)
    if pushed.view.tip() == source.commit:
        return []
    current = pushed._read(source.directory, None).snapshot
    assert current is not None
    changed = [source.directory] if source.files != current.files else []
    if source.spec != current.spec or source.spec_text != current.spec_text:
        changed.append(source.spec)
    return changed
