"""Another feature's artifacts under quiet and stealth (spec 2026-12-12-fr-branch-layout R13,
R20): `fr.artifacts.view.ArtifactView` over the placement branch as it was PUSHED.

The names are the clean layout's, whatever the branch holds: one still in the old layout is
read through a local conversion (`fr.placement.unconverted.clean_commit`), and one that cannot
be converted, or that holds both layouts, is a refusal that names the file. A name a caller
gives may be a new id, the folder's own name, or an id the artifact had before; the names it
is given back are the ids.

What was recorded after a merge is never in `files` or `show`: `ledger` and `ledger_file` give
it. `every` joins the two, as the layout does.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path, PurePosixPath

from fr.artifacts import paths
from fr.artifacts.clean_index import AFTER
from fr.artifacts.clean_layout import (
    EPICS,
    FEATURES,
    CleanLayout,
    clean_over,
    file_role,
    role_of,
)
from fr.artifacts.clean_names import RUN_SEPARATOR
from fr.artifacts.layout import MERGED, first_name, id_of_rel, is_one_file, repo_rel
from fr.artifacts.view import (
    ArtifactView,
    FeatureRef,
    FileProblem,
    FragmentVersion,
    ViewUnreachable,
    _cat,
    _cat_each,
    _git,
    _ls,
    write_below,
)
from fr.settings import SettingsError

_NO_CHECKOUT = ".fr-view"
"""The root of a layout that reads no checkout: a directory nothing makes."""


@dataclass(frozen=True)
class _File:
    """One file of a feature at a commit."""

    feature: str
    kind: str
    artifact: str
    key: str
    """How a reader names it: below the kind's directory of a `repo` checkout, by its id."""
    path: str
    after: bool


@dataclass(frozen=True)
class PlacementView(ArtifactView):
    """`ArtifactView` of the placement branch; `prefix` is the directory of the ref's tree that
    the placement's root is (empty under quiet)."""

    product: Path
    only: str | None = None
    """The feature that every read of one branch's feature is of, when it is known already."""

    def of_feature(self, fid: str) -> PlacementView:
        """This view, reading feature *fid* wherever a branch is asked about: a branch that was
        used again has more than one, and the branch alone would name the newest."""
        return replace(self, only=fid)

    # --- the layout it reads through

    @cached_property
    def _layouts(self) -> dict[str, CleanLayout]:
        return {}

    @cached_property
    def _read(self) -> dict[str, tuple[_File, ...]]:
        return {}

    def layout(self, commit: str | None = None) -> CleanLayout:
        """The clean layout over what the ref's tip (or *commit*) holds. It answers names and
        what the pushed branch says, and no file of it is on disk."""
        from fr.placement.merged import default_ref
        from fr.placement.unconverted import clean_commit

        sha = self._commit(commit)
        if sha not in self._layouts:
            ref, _ = default_ref(self.product)
            branch = ref.removeprefix("refs/remotes/").split("/", 1)[-1] if ref else None
            with self._reading():
                clean = clean_commit(
                    self.repo, sha, base=self.prefix, product=self.product, default_branch=branch
                )
            self._layouts[sha] = clean_over(
                self.repo / _NO_CHECKOUT, self.placement, product=self.product,
                pushed=(self.repo, clean), pushed_base=self.prefix,
            )  # fmt: skip
        return self._layouts[sha]

    def plan_directories(self) -> dict[str, str]:
        """Every physical plan directory and its owning feature, including incomplete ones."""
        layout = self.layout()
        out: dict[str, str] = {}
        with self._reading():
            names = _ls(self.repo, self.tip(), f"{self.prefix}/{FEATURES}".lstrip("/"))
        for path in names:
            parts = self._below(path).split("/")
            if len(parts) < 4:  # noqa: PLR2004
                continue
            fid = f"{parts[1]}-{parts[2]}"
            role = role_of(fid, parts[1], parts[3:])
            if parts[3:] == ["plans"] or (role and role[0] == "plan" and not role[2]):
                raise ViewUnreachable(f"unsafe dispatch file in place of directory {path!r}")
            if role and role[0] in ("plan", "journal-plans") and parts[3] != AFTER:
                directory = layout.path("plan", role[1], feature=fid)
                out[layout.name_of(directory)] = fid
        return out

    def dispatch_files(self, paths: list[str], *, commit: str | None = None) -> dict[str, str]:
        """Actual blobs at the tip (or at *commit*), not converted names or migrated text.

        Check modes before reading: a symlink is a blob too. A missing file, link,
        submodule or non-text file must not masquerade as an empty runner input.
        """
        from fr.artifacts.view import unsafe_path

        with self._reading():
            sha = commit or self.tip()
            raw = _git(self.repo, ["ls-tree", "-rz", sha, "--", *paths])
            names = []
            for entry in raw.split(b"\0"):
                if not entry:
                    continue
                meta, _, name = entry.decode("utf-8", "surrogateescape").partition("\t")
                if (
                    not meta.startswith(("100644 blob ", "100755 blob "))
                    or unsafe_path(name)
                    or "\\" in name
                    or not name.isprintable()
                ):
                    raise ViewUnreachable(f"unsafe dispatch file {name!r}")
                names.append(name)
            texts = _cat(self.repo, sha, names)
            for name in names:
                if name not in texts:
                    raise ViewUnreachable(f"cannot read {name}")
                if "\0" in texts[name]:
                    raise ViewUnreachable(f"binary dispatch file {name}")
                try:
                    texts[name].encode()
                except UnicodeError as e:
                    raise ViewUnreachable(f"{name} is not UTF-8") from e
            return texts

    def _clean(self, commit: str | None) -> str:
        pushed = self.layout(commit).pushed
        assert pushed is not None  # `layout` gives it
        return pushed[1]

    @contextmanager
    def _reading(self) -> Iterator[None]:
        with super()._reading():
            yield

    def _below(self, name: str) -> str:
        return name.removeprefix(f"{self.prefix}/") if self.prefix else name

    def _files(self, commit: str | None) -> tuple[_File, ...]:
        """Every file of every feature at the commit."""
        sha = self._clean(commit)
        if sha not in self._read:
            out = []
            with self._reading():
                names = _ls(self.repo, sha, f"{self.prefix}/{FEATURES}".lstrip("/"))
            for name in names:
                found = _file(name, self._below(name))
                if found is not None:
                    out.append(found)
            self._read[sha] = tuple(out)
        return self._read[sha]

    def _feature(self, branch: str, commit: str | None) -> str | None:
        return self.only or self.layout(commit).feature_of_branch(branch)

    def feature_of(self, branch: str, *, commit: str | None = None) -> str | None:
        return self._feature(branch, commit)

    def clean_commit(self, commit: str) -> str:
        """The commit that holds in the clean layout what *commit* holds: itself, or its
        conversion when it is in the old layout."""
        return self._clean(commit)

    def feature_at_tip(self, fid: str, commit: str) -> str:
        """The id at the tip of the feature that is *fid* at *commit*: *fid* itself when that
        commit is in the clean layout; else the one feature at the tip whose `formerly` names
        an old directory that *fid* was converted from (spec 2026-12-batch-landing-evidence),
        and its old spec too when one old directory held more than one. None of them, or more
        than one, is `ViewUnreachable`."""
        if self._clean(commit) == self._commit(commit):
            return fid
        entry = self.layout(commit).index.entries.get(fid)
        formerly = entry.file.formerly if entry is not None and entry.file is not None else None
        index = self.layout().index
        found = {
            now for old in (formerly.features if formerly is not None else ())
            for now, _ in index.old("features", old)
        }  # fmt: skip
        if len(found) > 1 and formerly is not None and formerly.spec is not None:
            found &= {now for now, _ in index.old("spec", formerly.spec)}
        if len(found) != 1:
            named = ", ".join(sorted(found)) or "none"
            raise ViewUnreachable(
                f"the feature {fid} of {commit[:12]} is in the old layout, and which feature it "
                f"is at the tip cannot be told ({named})"
            )
        return found.pop()

    def _artifact(self, fid: str, kind: str, name: str, commit: str | None) -> str | None:
        """The id of the artifact that *name* names among those *fid* has of *kind*: an id, a
        folder's own name, or an id from before; None when it has none of that name."""
        layout = self.layout(commit)
        for asked in (name, f"{fid}{RUN_SEPARATOR}{name}"):
            try:
                found = layout.id_of(layout.path(kind, asked, feature=fid))
            except paths.AmbiguousArtifactError:
                raise
            except SettingsError:
                continue
            if found is not None:
                return found[1]
        return None

    def _texts(
        self, kind: str, fid: str, commit: str | None, *, after: bool, artifact: str | None = None
    ) -> dict[str, str]:
        wanted = [
            f for f in self._files(commit)
            if f.feature == fid and f.kind == kind and f.after == after
            and artifact in (None, f.artifact)
        ]  # fmt: skip
        with self._reading():
            texts = _cat(self.repo, self._clean(commit), [f.path for f in wanted])
        absent = next((f.path for f in wanted if f.path not in texts), None)
        if absent is not None:
            raise self._refusal(f"{absent} cannot be read")
        paths_of: dict[str, str] = {}
        for f in wanted:
            if (other := paths_of.setdefault(f.key, f.path)) != f.path:
                raise ViewUnreachable(
                    f"{other} and {f.path} at {self._clean(commit)[:12]} in {self.repo} are both "
                    f"the {kind} {f.key} of {fid}: which one it is cannot be told"
                )
        return {f.key: texts[f.path] for f in sorted(wanted, key=lambda f: f.key)}

    # --- one feature's files

    def show(self, kind: str, name: str, *, branch: str, commit: str | None = None) -> str | None:
        fid = self._feature(branch, commit)
        if fid is None:
            return None
        asked, _, inside = name.partition("/")
        if is_one_file(kind):
            asked = asked.removesuffix(PurePosixPath(asked).suffix)
        artifact = self._artifact(fid, kind, asked, commit)
        if artifact is None:
            return None
        found = self._texts(kind, fid, commit, after=False, artifact=artifact)
        if is_one_file(kind):
            return next(iter(found.values()), None)
        return found.get(f"{artifact}/{inside}")

    def files(
        self, kind: str, *, branch: str, commit: str | None = None, below: str = ""
    ) -> dict[str, str]:
        fid = self._feature(branch, commit)
        sub = below.strip("/")
        if ".." in sub.split("/"):
            raise self._refusal(f"{below!r} is not below the {kind} directory")
        if fid is None:
            return {}
        if not sub:
            return self._texts(kind, fid, commit, after=False)
        name, _, inside = sub.partition("/")
        artifact = self._artifact(fid, kind, name, commit)
        if artifact is None:
            return {}
        texts = self._texts(kind, fid, commit, after=False, artifact=artifact)
        at = f"{artifact}/{inside}"
        return {k: t for k, t in texts.items() if not inside or k == at or k.startswith(f"{at}/")}

    def names_run(
        self, served: str, field: object, *, feature: str, commit: str | None = None
    ) -> bool:
        from fr.artifacts.layout import names_run

        return names_run(self.layout(commit), served, field, feature=feature)

    def checkout_root(self) -> Path:
        """Where the ref's tree is checked out, whether or not it was here."""
        from fr.placement.quiet import worktree_path

        return worktree_path(self.product) if self.placement == paths.QUIET else self.repo

    def place(self, kind: str, name: str, *, feature: str, commit: str | None = None) -> str:
        """The path, in the ref's tree, of the artifact *name* of *feature*."""
        layout = self.layout(commit)
        rel = layout.name_of(layout.path(kind, name, feature=feature))
        return f"{self.prefix}/{rel}" if self.prefix else rel

    def find(self, kind: str, *names: str, commit: str | None = None) -> tuple[str, str] | None:
        """(feature, id) of the artifact of *kind* that the first of *names* with one names, by
        its id, its folder's name or an id from before; None when the ref holds none. One that
        more than one feature holds is refused (`paths.AmbiguousArtifactError`)."""
        layout = self.layout(commit)
        for name in names:
            try:
                path = layout.path(kind, name)
            except paths.AmbiguousArtifactError:
                raise
            except SettingsError:
                continue
            home, found = layout.home_of(path), layout.id_of(path)
            if home is None or found is None:
                continue
            if any(
                (f.feature, f.kind, f.artifact) == (home.feature, *found)
                for f in self._files(commit)
            ):
                return home.feature, found[1]
        return None

    def artifact(self, kind: str, *names: str) -> dict[str, str]:
        """The files of the artifact of *kind* that the first of *names* with one names, in
        whichever feature, each by its name inside the artifact (its own for a kind of one
        file); empty when the ref holds none. What was recorded after the merge is left out."""
        found = self.find(kind, *names)
        if found is None:
            return {}
        texts = self._texts(kind, found[0], None, after=False, artifact=found[1])
        return {k.removeprefix(f"{found[1]}/"): t for k, t in texts.items()}

    def fragments(self) -> list[tuple[str, str, bool]]:
        """(path, text, recorded after its merge?) of every acceptance fragment the ref holds,
        the one that belongs to no feature among them."""
        layout, sha = self.layout(), self._clean(None)
        with self._reading():
            at = {}
            for name in _ls(self.repo, sha, self.prefix):
                rel = self._below(name)
                if (layout.id_of(rel) or ("",))[0] == "acceptance-fragment":
                    home = layout.home_of(rel)
                    at[name] = home is not None and home.after_merge
            texts = _cat(self.repo, sha, list(at))
        return [(name, texts[name], after) for name, after in at.items() if name in texts]

    def first_places(self, kind: str, name: str, *, feature: str) -> list[str]:
        """`place`, and every path the artifact was at before a conversion: whoever asks the
        ref's history when it was added asks for all of them."""
        layout = self.layout()
        out = [self.place(kind, name, feature=feature)]
        olds = layout.known_as(kind, name)
        entry = layout.index.entries.get(feature)
        formerly = entry.file.formerly if entry is not None and entry.file is not None else None
        for directory in formerly.features if formerly is not None else ():
            for old in sorted(olds):
                for k in (kind, f"{kind}-archived"):
                    with_base = f"{self.prefix}/{FEATURES}/{directory}/{repo_rel(k, old)}"
                    out.append(with_base.lstrip("/"))
        return out

    # --- what was recorded after a merge

    def ledger(self, kind: str, *, feature: str, commit: str | None = None) -> dict[str, str]:
        return self._texts(kind, self._fid(feature, commit), commit, after=True)

    def ledger_of(
        self, kind: str, name: str, *, feature: str, commit: str | None = None
    ) -> str | None:
        """Named as `show` names it, never by the key `ledger` gives: a converted feature's
        reader asks by the old name its cursor kept, which the clean layout serves by another."""
        found = self.ledger_named(kind, name, feature=feature, commit=commit)
        return None if found is None else found[1]

    def ledger_named(
        self, kind: str, name: str, *, feature: str, commit: str | None = None
    ) -> tuple[str, str] | None:
        fid = self._fid(feature, commit)
        # only the kind's own suffix: a bare name may have a dot in it (review l-errors-r10)
        suffix = PurePosixPath(repo_rel(kind, "x")).suffix if is_one_file(kind) else ""
        artifact = self._artifact(fid, kind, name.removesuffix(suffix), commit)
        if artifact is None:
            return None
        found = self._texts(kind, fid, commit, after=True, artifact=artifact)
        return next(iter(found.items()), None)

    def shown_name(self, kind: str, name: str, *, feature: str) -> str:
        """The path the branch gives the file now (`features/<YYYY-MM>/<name>/spec.md`), not
        the name a converted feature's cursor kept (`<date>-<slug>-design.md`), and never the
        bare `spec.md` every feature's spec has: a message names what is there, and whose."""
        asked = name.removesuffix(PurePosixPath(name).suffix) if is_one_file(kind) else name
        try:
            return self.place(kind, asked, feature=feature)
        except SettingsError, paths.AmbiguousArtifactError:  # the message keeps the asked name
            return name

    def _fid(self, feature: str, commit: str | None) -> str:
        found = self.layout(commit).home_of(self.layout(commit).record_dir(feature) / "x")
        assert found is not None  # a record's directory is in a feature
        return found.feature

    def ledger_file(self, name: str, *, feature: str, commit: str | None = None) -> str | None:
        if "/" in name or not name.strip("."):
            raise self._refusal(
                f"{feature!r}/{name!r} is no file of what is recorded after a merge"
            )
        layout = self.layout(commit)
        rel = layout.name_of(layout.record_dir(feature) / name)
        path = f"{self.prefix}/{rel}" if self.prefix else rel
        with self._reading():
            return _cat(self.repo, self._clean(commit), [path]).get(path)

    def merge_records(self, *, branch: str, commit: str | None = None) -> str | None:
        fid = self._feature(branch, commit)
        return None if fid is None else next(
            (f.records for f in self.layout(commit).features() if f.id == fid), None
        )  # fmt: skip

    def last_change(self, branch: str, feature: str, *, commit: str | None = None) -> str | None:
        """Asked of the branch as it is, so a conversion made here is no change."""
        layout = self.layout(commit)
        fid = self._fid(feature, commit)
        entry = layout.index.entries.get(fid)
        dirs = [layout.name_of(layout.place(fid))]
        if entry is not None and entry.file is not None and entry.file.formerly is not None:
            for old in entry.file.formerly.features:
                dirs += [f"{FEATURES}/{old}", f"{paths.LEDGER_DIR}/{old}"]
        roots = [f"{self.prefix}/{d}" if self.prefix else d for d in dirs]
        with self._reading():
            out = _git(self.repo, ["log", "-1", "--format=%cI", self._commit(commit), "--", *roots])
        return out.decode().strip() or None

    def fragment_versions(self) -> list[FragmentVersion]:
        """Those from before a conversion too, each for every feature that was made of the old
        directory that held it."""
        layout, sha = self.layout(), self._clean(None)
        tops = [f"{self.prefix}/{d}" if self.prefix else d for d in (FEATURES, paths.LEDGER_DIR)]
        wants: list[tuple[str, str]] = []
        at: dict[str, list[tuple[str, bool]]] = {}
        with self._reading():
            log = _git(
                self.repo,
                ["-c", "core.quotePath=false", "log", "-m", "--no-renames", "--diff-filter=d",
                 "--format=commit %H", "--name-only", sha, "--", *tops],
            )  # fmt: skip
            commit = ""
            for line in log.decode("utf-8", "surrogateescape").splitlines():
                if line.startswith("commit "):
                    commit = line.removeprefix("commit ")
                    continue
                if not line or not line.removesuffix('"').endswith(".yaml"):
                    continue
                if line.startswith('"'):
                    raise ViewUnreachable(f"{commit[:12]} holds a name git can only quote")
                if line not in at:
                    at[line] = _fragment_homes(layout, self._below(line))
                if at[line]:
                    wants.append((commit, line))
            texts = _cat_each(self.repo, wants)
        return [
            FragmentVersion(fid, after, path, text)
            for (_, path), text in texts.items()
            for fid, after in at[path]
        ]

    # --- every feature

    def features(self, *, commit: str | None = None) -> list[FeatureRef]:
        return [FeatureRef(f.id, f.branch) for f in self.layout(commit).features()]

    def every(
        self,
        kind: str,
        *,
        commit: str | None = None,
        problems: list[FileProblem] | None = None,
    ) -> dict[str, dict[str, str]]:
        """What a feature gained after its merge is joined to what it had."""
        with self._reading():
            return self.layout(commit).every(kind, problems=problems)

    def epics(self) -> dict[str, str]:
        return self._epic_files("epic.md")

    def epic_closed(self) -> dict[str, str]:
        return self._epic_files("closed.yaml")

    def _epic_files(self, name: str) -> dict[str, str]:
        """Epic slug -> the text of its file *name* at the ref; empty for a directory with a
        newline in its name, which git's batch cannot be asked for and is no epic slug."""
        sha = self._clean(None)
        top = f"{self.prefix}/{EPICS}" if self.prefix else EPICS
        with self._reading():
            names = {
                parts[0]: n for n in _ls(self.repo, sha, top)
                if (parts := n.removeprefix(f"{top}/").split("/"))[1:] == [name]
            }  # fmt: skip
            texts = _cat(self.repo, sha, list(names.values()))
        for path in names.values():
            if path not in texts and "\n" not in path:
                raise ViewUnreachable(f"cannot read {path} at {self.ref}")
        return {slug: texts.get(path, "") for slug, path in names.items()}

    def holds(self, rel: str) -> bool:
        layout = self.layout()
        try:
            path = layout.name_of(layout.emitted(rel))
        except paths.AmbiguousArtifactError:
            return True  # more than one holds it
        except SettingsError:
            return False
        full = f"{self.prefix}/{path}" if self.prefix else path
        if path.startswith(f"{FEATURES}/"):
            names = [f.path for f in self._files(None)]
        else:  # what belongs to no feature (R8), and the epics
            with self._reading():
                names = _ls(self.repo, self._clean(None), full.rpartition("/")[0])
        return any(n == full or n.startswith(f"{full}/") for n in names)

    def snapshot(
        self, rels: tuple[str, ...] | list[str], dest: Path, *, branch: str,
        commit: str | None = None,
    ) -> Path:  # fmt: skip
        """What was recorded after the merge is left out, as `files` leaves it. An artifact
        asked for by a name it had before is written by that name."""
        self._commit(commit)
        fid = self._feature(branch, commit)
        layout, wanted = self.layout(commit), {}
        mine = [f for f in self._files(commit)
                if f.feature == fid and not f.after and f.kind in paths.KIND_DIRS]  # fmt: skip
        for rel in (r.strip("/") for r in rels):
            found = id_of_rel(rel)
            with suppress(SettingsError):  # an id no feature has names nothing here
                at = layout.id_of(layout.path(*found)) if found is not None else None
            for f in mine:
                inside = f.key.partition("/")[2] if not is_one_file(f.kind) else ""
                if found is not None:
                    there = rel if (f.kind, f.artifact) == at else ""
                else:  # a directory of them: each by the name that the records call it
                    there = repo_rel(f.kind, first_name(layout, f.kind, f.artifact))
                    there = there if there.startswith(f"{rel}/") else ""
                if there:
                    wanted[f.path] = f"{there}/{inside}" if inside else there
        with self._reading():
            texts = _cat(self.repo, self._clean(commit), list(wanted))
        return write_below(dest, {wanted[p]: t for p, t in texts.items()})

    def on_disk(self, branch: str | None = None, *, feature: str | None = None) -> CleanLayout:
        """The layout of a checkout of *branch* (or of *feature*, when the caller knows the
        feature already: a branch used again names its newest) that holds what the ref does: a
        copy, made once in a process for each commit, for a reader that opens files."""
        from fr.placement.unconverted import _copy

        sha = self._clean(None)
        with self._reading():
            top = _copy(self.repo, sha, self.prefix, sha)
        layout = clean_over(top, self.placement, product=self.product)
        own = feature or (layout.feature_of_branch(branch) if branch is not None else None)
        return clean_over(top, self.placement, own, product=self.product)


def _file(path: str, rel: str) -> _File | None:
    """The file *path* of the ref's tree, *rel* below the placement's root."""
    parts = rel.split("/")
    if len(parts) < 4:  # noqa: PLR2004
        return None
    fid = f"{parts[1]}-{parts[2]}"
    role = file_role(fid, parts[1], parts[3:])
    if role is None:
        return None
    kind, artifact, inside = role
    if kind == MERGED:
        return None
    if kind == "evidence":
        key = artifact
    elif is_one_file(kind):
        key = f"{artifact}{PurePosixPath(path).suffix}"
    else:
        key = f"{artifact}/{inside}" if inside else artifact
    return _File(fid, kind, artifact, key, path, parts[3] == AFTER)


def _fragment_homes(layout: CleanLayout, rel: str) -> list[tuple[str, bool]]:
    """(feature, recorded after its merge?) of the acceptance fragment *rel*, a name that some
    commit of the branch had, in either layout; empty for what is no fragment."""
    parts = rel.split("/")
    fragments = repo_rel("acceptance-fragment", "x").rpartition("/")[0]
    if parts[0] in (FEATURES, paths.LEDGER_DIR) and "/".join(parts[2:-1]) == fragments:
        held = [fid for fid, _ in layout.index.old("features", parts[1])]
        return [(fid, parts[0] == paths.LEDGER_DIR) for fid in held or [parts[1]]]
    home, found = layout.home_of(rel), layout.id_of(rel)
    if home is None or found is None or found[0] != "acceptance-fragment":
        return []
    return [(home.feature, home.after_merge)]


def placement_view(product: Path) -> PlacementView:
    """The view of the checkout *product*, which is under quiet or stealth."""
    product = Path(product)
    if paths.outside_repo(product) == paths.QUIET:
        return PlacementView(paths.QUIET, product, paths.MEMORY_REF, "", product)
    from fr.placement import stealth

    found = stealth.marker_tracking(product)
    assert found is not None  # `outside_repo` read the same marker
    tracking, target = found
    clone = stealth.worktree_path(product, tracking)
    return PlacementView(paths.STEALTH, clone, stealth._remote_ref(tracking), target, product)


__all__ = ["PlacementView", "placement_view"]
