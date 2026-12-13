"""The one reader of an artifact that is not the caller's own working copy (spec
2026-12-03-metadata-off-product-branch R1).

A view reads git objects at a ref and needs no worktree:

- `repo`: the product's default ref (`refs/remotes/origin/<default>`), no prefix;
- quiet: the product clone's `refs/remotes/origin/fr`, below `features/`;
- stealth: the tracking clone's remote ref, below `<target-dir>/features/`.

A caller names a feature by its branch (`paths.checked_feature_id`); under `repo` there is
one feature, the default branch, whose root is the tree itself. Three reads: the files of a
kind for one feature (`files`, `show`), for every feature (`every`, `features`), and a copy
laid out as under `repo` (`snapshot`). Each reads at the ref's tip, or at `commit=`.

`_ls` and `_cat` are the two git calls every read goes through (one `ls-tree`, one
`cat-file --batch`; `_ls_each` is `_ls` for many directories at once), with git's
credential-free, prompt-free environment (`fr.git`).
Pure: no `typer`, no console, no `fr.commands`, no `fr.triage`.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.layout import TodayLayout, TodayTree, layout_of, repo_rels
from fr.settings import SettingsError


class ViewUnreachable(SettingsError):  # noqa: N818 - reads as the state it names
    """The view could not read its ref (R3): never an empty answer that reads as "none
    exist". The message names the placement, the ref and the fetch that fixes it."""


class ViewFileError(ViewUnreachable):
    """One file of one feature root could not be read as this fr's shape (a migration or a
    parser refused it). A gating read fails with it, naming the feature and the file, so a
    file planted on `fr` never reads as "that feature has none"."""


@dataclass(frozen=True)
class FileProblem:
    """A file `every(..., problems=...)` skipped: its feature, its key, and why."""

    feature: str
    key: str
    why: str

    def line(self) -> str:
        return f"skipped {self.key} of feature {self.feature or '(the default branch)'}: {self.why}"


def _registry_kind(view_kind: str, key: str) -> tuple[str, str] | None:
    """(registry kind, file suffix) of the file *key* of *view_kind*, or None for a file no
    registered kind stamps (a plan's other files, a spec's attachments)."""
    suffix = ".md" if key.endswith(".md") else ".yaml"
    if view_kind == "run":
        if suffix != ".yaml":  # a shape file or a rendered PR body: stamped by no kind
            return None
        return ("record" if ".records/" in key else "run", suffix)
    if view_kind == "plan":
        return ("plan", suffix) if key.endswith("_meta.yaml") else None
    if view_kind.startswith("journal"):
        return ("journal", suffix)
    from fr.artifacts.registry import ARTIFACT_KINDS

    same = ARTIFACT_KINDS.get(view_kind)
    if same is not None and same.viewed_as_itself:
        return (view_kind, suffix)
    return None


def registry_kinds() -> frozenset[str]:
    """Every registry kind a read across features migrates in memory (`_as_current`): what
    `_registry_kind` names for any view kind. A hop of one of them must run in memory
    (`runner.migrate_text`), held by `tests/unit/test_migrate_text.py`."""
    probes = ("a.yaml", "a.md", "p/_meta.yaml", "r.records/s.yaml")
    return frozenset(
        known[0]
        for view_kind in paths.KIND_DIRS
        for key in probes
        if (known := _registry_kind(view_kind, key)) is not None
    )


class NewerStamp(Exception):  # noqa: N818 - reads as the state it names
    """A file stamped newer than this fr: its root is to be read with a newer fr (R27)."""


def _as_current(view_kind: str, key: str, text: str) -> str:
    """*text* as this fr reads it (`runner.migrate_text`); a file no kind stamps and one
    that declares no stamp come back as they are. One stamped newer than this fr raises
    `NewerStamp`: this fr cannot read it, and a closed-world parser would misread it."""
    from fr.artifacts import runner
    from fr.artifacts.registry import PRE_FRAMEWORK_VERSION

    known = _registry_kind(view_kind, key)
    if known is None:
        return text
    kind, suffix = known
    version = runner.text_version(kind, text, suffix=suffix)  # an unreadable carrier raises
    current = runner.MIGRATIONS.kind(kind).current_version
    if version > current:
        raise NewerStamp(
            f"written by a newer fr ({kind} stamp {version}, this fr reads {current}); "
            "upgrade fr to read this feature root"
        )
    if version == PRE_FRAMEWORK_VERSION:
        return text
    return runner.migrate_text(kind, text, suffix=suffix)


@dataclass(frozen=True)
class FeatureRef:
    """One feature root at the ref: its id, and the branch its `OWNER` file names there
    (None when the root holds no `OWNER`)."""

    id: str
    branch: str | None


def _git(
    repo: Path, args: list[str], stdin: bytes | None = None, *, missing_ok: bool = False
) -> bytes:
    """`git <args>` in *repo*, raw stdout; a run git could not make or a non-zero exit
    raises `ViewUnreachable` with git's own words. *missing_ok*: a `rev-parse --verify
    --quiet` that names nothing (exit 1, git silent) is empty stdout, the one failure that
    means "no such commit"; any other is still raised (l-errors-r12)."""
    from fr.git import _GIT_ENV, GIT_TIMEOUT_SECONDS, git_argv

    try:
        done = subprocess.run(
            git_argv(repo, *args),
            cwd=repo,
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
            env={**os.environ, **_GIT_ENV},
            input=stdin,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ViewUnreachable(f"cannot run `git {' '.join(args[:2])}` in {repo}: {e}") from e
    if done.returncode != 0:
        why = done.stderr.decode("utf-8", "replace").strip()
        if missing_ok and done.returncode == 1 and not why:
            return b""
        raise ViewUnreachable(f"`git {' '.join(args[:2])}` failed in {repo}: {why}")
    return done.stdout


def _ls(repo: Path, commit: str, prefix: str, *, recursive: bool = True) -> list[str]:
    """The paths at *commit* below *prefix* (`git ls-tree [-r] --name-only -z`), whole
    path components only; the directory's own entries when not *recursive*."""
    args = ["ls-tree", "--name-only", "-z", *(["-r"] if recursive else [])]
    base = prefix.rstrip("/")
    out = _git(repo, [*args, "--end-of-options", commit, "--", f"{base}/" if base else "."])
    names = [raw.decode("utf-8", "surrogateescape") for raw in out.split(b"\0") if raw]
    _refuse_unsafe(repo, commit, names)
    return [n for n in names if not base or n.startswith(f"{base}/")]


def _refuse_unsafe(repo: Path, commit: str, names: list[str]) -> None:
    for name in names:
        if unsafe_path(name):
            raise ViewUnreachable(
                f"{name!r} at {commit[:12]} in {repo} has a component (empty, `.`, `..` or "
                "`.git`) that would write outside a copy of the tree; refusing to read it"
            )


Listed = tuple[str, str, str]
"""A directory to list: a commit, a root in its tree, and a directory below that root."""


class _Trees:
    """Tree objects of one repository, each read once, a level at a time."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self.held: dict[str, list[tuple[str, str, bool]]] = {}
        """What a tree was asked by (its id, or `<commit>:<path>`) -> its entries in git's
        order: name, id, whether a tree."""

    def load(self, names: Iterable[str]) -> None:
        """Read the trees of *names* not held yet, in one process; one git does not answer
        with a tree stays out of `held`."""
        asked = [n for n in dict.fromkeys(names) if n not in self.held]
        for name, got in zip(asked, _objects(self.repo, asked), strict=True):
            if got is not None and got[1] == b"tree":
                oid, _, body = got
                entry = re.compile(rb"([0-7]+) ([^\0]+)\0(.{%d})" % (len(oid) // 2), re.DOTALL)
                self.held[name] = [
                    (path.decode("utf-8", "surrogateescape"), sha.hex(), int(mode, 8) == 0o40000)
                    for mode, path, sha in entry.findall(body)
                ]

    def entries(self, name: str) -> list[tuple[str, str, bool]]:
        if name not in self.held:
            raise ViewUnreachable(f"git cannot read the tree {name} in {self.repo}")
        return self.held[name]

    def files(self, name: str, prefix: str) -> list[str]:
        """Every file below the tree *name*, at *prefix*, in `ls-tree -r`'s order."""
        out: list[str] = []
        for path, oid, is_tree in self.entries(name):
            out += self.files(oid, f"{prefix}{path}/") if is_tree else [f"{prefix}{path}"]
        return out


def _ls_each(repo: Path, wants: Iterable[Listed]) -> dict[Listed, list[str] | ViewUnreachable]:
    """`_ls(repo, commit, f"{root}/{sub}")` for each of *wants*, or the refusal it raises. The
    processes it takes depend on how deep the directories are, never on how many are asked
    for (gh#2024).

    A path git finds nothing at is followed from the commit's own tree, entry by entry, for
    git says `missing` of an absent path and of one it could not read alike."""
    asked = list(dict.fromkeys(wants))
    trees = _Trees(repo)
    roots = {w: f"{w[0]}:{w[1]}" for w in asked if "\n" not in w[1]}
    trees.load(roots.values())
    out: dict[Listed, list[str] | ViewUnreachable] = {}
    at: dict[Listed, tuple[str, list[str]]] = {}  # the tree each stands in, the way still to go
    for want in asked:
        commit, root, sub = want
        below = [step for step in sub.split("/") if step]
        if roots.get(want) in trees.held:
            at[want] = (roots[want], below)
        else:
            at[want] = (f"{commit}^{{tree}}", [*root.split("/"), *below])
    while going := {w: here for w, here in at.items() if here[1]}:
        trees.load(name for name, _ in going.values())
        for want, (name, (step, *rest)) in going.items():
            try:
                found = next((e for e in trees.entries(name) if e[0] == step), None)
            except ViewUnreachable as e:
                out[want] = e
            else:
                if found is not None and found[2]:
                    at[want] = (found[1], rest)
                    continue
                out[want] = []
            del at[want]
    level = {name for name, _ in at.values()}
    while level:
        trees.load(level)
        level = {
            oid
            for name in level
            for _, oid, is_tree in trees.held.get(name, [])
            if is_tree and oid not in trees.held
        }
    for want, (name, _) in at.items():
        commit, root, sub = want
        try:
            names = trees.files(name, f"{root}/{sub}".strip("/") + "/")
            _refuse_unsafe(repo, commit, names)
        except ViewUnreachable as e:
            out[want] = e
        else:
            out[want] = names
    return {want: out[want] for want in asked}


def unsafe_path(rel: str) -> bool:
    """A tree path no copy of the tree may be written from: a component that is empty, `.`
    or `..` (it leaves the root) or that casefolds to `.git` (it plants git's own files)."""
    return any(part in ("", ".", "..") or part.casefold() == ".git" for part in rel.split("/"))


def _cat(repo: Path, commit: str, rels: list[str]) -> dict[str, str]:
    """*rels* at *commit*, one `git cat-file --batch`; a path absent there is left out.
    Bytes that are not UTF-8 are kept (`surrogateescape`), so `.encode("utf-8",
    "surrogateescape")` gives the blob back exactly."""
    return {rel: text for (_, rel), text in _cat_each(repo, [(commit, r) for r in rels]).items()}


def _cat_each(repo: Path, wants: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """`_cat` for paths at commits of their own: `(commit, path)` -> the text there."""
    wanted = [w for w in dict.fromkeys(wants) if "\n" not in w[1]]
    if not wanted:
        return {}
    texts = _objects(repo, [f"{commit}:{r}" for commit, r in wanted])
    return {
        want: got[2].decode("utf-8", "surrogateescape")
        for want, got in zip(wanted, texts, strict=True)
        if got is not None and got[1] == b"blob"  # not a tree or a commit
    }


def _objects(repo: Path, names: list[str]) -> list[tuple[str, bytes, bytes] | None]:
    """The object each of *names* names, `(id, type, content)`, in one `git cat-file --batch`;
    None for one git does not hold."""
    if not names:
        return []
    query = "".join(f"{n}\n" for n in names).encode("utf-8", "surrogateescape")
    out = _git(repo, ["cat-file", "--batch"], stdin=query)
    found: list[tuple[str, bytes, bytes] | None] = []
    pos = 0
    for _ in names:
        end = out.index(b"\n", pos)
        line = out[pos:end]
        pos = end + 1
        # `<object> missing` / `<object> ambiguous` echo the query, whose path may hold
        # spaces; a found object's header is `<sha> <type> <size>`. `<sha> submodule` is an
        # entry for a commit of another repository.
        if line.endswith((b" missing", b" ambiguous", b" submodule")):
            found.append(None)
            continue
        oid, kind, size_text = line.rsplit(b" ", 2)
        size = int(size_text)
        found.append((oid.decode(), kind, out[pos : pos + size]))
        pos += size + 1
    return found


def _first_wins(per_prefix: list[dict[str, str]]) -> dict[str, str]:
    """One mapping from mappings in prefix order: an earlier (the live root's) key wins."""
    out: dict[str, str] = {}
    for found in per_prefix:
        for key, text in found.items():
            out.setdefault(key, text)
    return dict(sorted(out.items()))


@dataclass(frozen=True)
class ArtifactView:
    """Where another feature's artifacts are read: the placement, the git repository that
    holds them, the ref, and the directory feature roots sit in below the ref's tree
    (empty under `repo`)."""

    placement: str
    repo: Path
    ref: str | None
    prefix: str

    @cached_property
    def _tree(self) -> TodayTree:
        """The names of the ref's tree; *prefix* is its `features`."""
        return TodayTree(self.placement, self.prefix.rpartition("/")[0])

    def checkout(self, product: Path) -> TodayLayout:
        """The layout of the checkout this view's ref is kept in, where a feature's file
        stands, or would stand if it were checked out: under quiet the product's `fr`
        worktree, under stealth the tracking clone (its repository is `repo`)."""
        if self.placement == paths.QUIET:
            from fr.placement.quiet import worktree_path

            top = worktree_path(product)
        else:
            top = self.repo / self._tree.base
        return layout_of(paths.ArtifactSpace(self.placement, top), Path(product))

    def tree_name(self, name: str) -> str:
        """*name*, below that checkout's root, as the ref's tree names it."""
        base = self._tree.base
        return f"{base}/{name}" if base else name

    @cached_property
    def _tip(self) -> str | None:
        """The ref's commit, resolved once per view; None when it names none. A git that
        cannot run there (a missing clone, a timeout) is this view's refusal with git's own
        words, never "names no commit" (l-errors-r12)."""
        if self.ref is None:
            return None
        if not self.repo.is_dir():
            raise self._refusal(f"the repository {self.repo} is not there")
        try:
            out = _git(
                self.repo,
                ["rev-parse", "--verify", "--quiet", f"{self.ref}^{{commit}}"],
                missing_ok=True,
            )
        except ViewUnreachable as e:
            raise self._refusal(str(e)) from e
        return out.decode().strip() or None

    def tip(self) -> str:
        """The ref's commit, or `ViewUnreachable` when it names none: what a caller keys a
        memo of its reads on, since a read at a commit never changes."""
        return self._commit(None)

    def _fetch(self) -> str:
        """The command that brings the ref back."""
        branch = self._default_branch()
        if self.placement == paths.QUIET:
            return "git fetch origin fr"
        if self.placement == paths.STEALTH:
            return f"git -C {self.repo} fetch origin {branch or '<branch>'}"
        return f"git fetch origin {branch or '<default branch>'}"

    def _refusal(self, why: str) -> ViewUnreachable:
        ref = self.ref or "the default ref (none is named: no remote, or none fetched)"
        return ViewUnreachable(
            f"placement {self.placement}: cannot read fr's artifacts at {ref} in {self.repo}: "
            f"{why}. Fetch it (`{self._fetch()}`) and run the command again; fr will not "
            "answer as if no artifact existed (R3)"
        )

    def _commit(self, commit: str | None) -> str:
        """The commit a read is made at: *commit* when given, verified to be a commit
        git has (a `cat-file --batch` read of an unknown one says "missing", which would
        read as "absent"), else the ref's tip."""
        if commit is None:
            sha = self._tip
            if sha is None:
                raise self._refusal("the ref names no commit here")
            return sha
        try:
            out = _git(
                self.repo,
                ["rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}"],
                missing_ok=True,
            )
        except ViewUnreachable as e:  # git itself failed: its words, not "no such commit"
            raise self._refusal(str(e)) from e
        if not out.strip():
            raise self._refusal(f"commit {commit} is not a commit this repository has")
        return out.decode().strip()

    @contextmanager
    def _reading(self) -> Iterator[None]:
        """Any git failure of a read is this view's refusal, naming its ref."""
        try:
            yield
        except ViewUnreachable as e:
            raise self._refusal(str(e)) from e

    def _root(self, branch: str) -> str:
        """*branch*'s feature root below the ref's tree, `/`-terminated (empty under
        `repo`)."""
        if not self.prefix:
            return ""
        return f"{self._tree.feature(paths.checked_feature_id(branch))}/"

    def show(self, kind: str, name: str, *, branch: str, commit: str | None = None) -> str | None:
        """*name* below *kind*'s directory of *branch*'s feature, or None when absent."""
        rels = [f"{self._root(branch)}{d}/{name}" for d in repo_rels(kind)]
        sha = self._commit(commit)
        with self._reading():
            found = _cat(self.repo, sha, rels)
        return next((found[r] for r in rels if r in found), None)

    def files(
        self, kind: str, *, branch: str, commit: str | None = None, below: str = ""
    ) -> dict[str, str]:
        """Every file of *kind* for *branch*'s feature, keyed relative to the kind's
        directory; with *below* (a name or path inside it, no `..`) only what sits there,
        so a reader of one plan folder reads one plan, not every plan."""
        sha = self._commit(commit)
        sub = below.strip("/")
        if ".." in sub.split("/"):
            raise self._refusal(f"{below!r} is not below the {kind} directory")
        found = []
        for d in repo_rels(kind):
            base = f"{self._root(branch)}{d}/"
            with self._reading():
                names = _ls(self.repo, sha, f"{base}{sub}" if sub else base)
                texts = _cat(self.repo, sha, names)
            found.append({rel.removeprefix(base): text for rel, text in texts.items()})
        return _first_wins(found)

    def ledger_prefix(self, feature: str) -> str:
        """*feature*'s ledger root below the ref's tree (`ledger/<id>`, beside `features/`),
        `/`-terminated; "" under `repo`, which has no ledger (R6)."""
        if not self.prefix:
            return ""
        return f"{self._tree.ledger(feature)}/"

    def ledger(self, kind: str, *, feature: str, commit: str | None = None) -> dict[str, str]:
        """Every file of *kind* in *feature*'s ledger root (a feature id), keyed relative to
        the kind's directory: what was recorded for it after its merge (R6). Empty under
        `repo`."""
        if not self.prefix:
            return {}
        if not feature.strip(".") or unsafe_path(feature) or "/" in feature:
            raise self._refusal(f"{feature!r} is not a feature id")
        root = self.ledger_prefix(feature)
        sha = self._commit(commit)
        found = []
        for d in repo_rels(kind):
            base = f"{root}{d}/"
            with self._reading():
                texts = _cat(self.repo, sha, _ls(self.repo, sha, base))
            found.append({rel.removeprefix(base): text for rel, text in texts.items()})
        return _first_wins(found)

    def fragment_versions(self) -> list[tuple[str, str]]:
        """`(path, text)` of every version of every acceptance fragment the ref's history
        holds, in the feature roots and the ledger roots (`ledger_prefix`): whatever a merged
        feature was frozen at is among them, though its tip may say otherwise. Empty under
        `repo`."""
        if not self.prefix:
            return []
        dirs = tuple(f"/{d}/" for d in repo_rels("acceptance-fragment"))
        tops = (self._tree.features, self._tree.ledgers)
        wants: list[tuple[str, str]] = []
        with self._reading():
            log = _git(
                self.repo,
                ["-c", "core.quotePath=false", "log", "-m", "--no-renames", "--diff-filter=d",
                 "--format=commit %H", "--name-only", self._commit(None), "--", *tops],
            )  # fmt: skip
            commit = ""
            for line in log.decode("utf-8", "surrogateescape").splitlines():
                if line.startswith("commit "):
                    commit = line.removeprefix("commit ")
                elif any(d in line for d in dirs):
                    if line.startswith('"'):
                        raise ViewUnreachable(f"{commit[:12]} holds a name git can only quote")
                    wants.append((commit, line))
            return [(path, text) for (_, path), text in _cat_each(self.repo, wants).items()]

    def ledger_file(self, name: str, *, feature: str, commit: str | None = None) -> str | None:
        """The file *name* directly in *feature*'s ledger root (`gate-passes.yaml`, R7), or
        None when it is absent or the placement is `repo`, which has no ledger."""
        if not self.prefix:
            return None
        if not feature.strip(".") or unsafe_path(feature) or "/" in feature or "/" in name:
            raise self._refusal(f"{feature!r}/{name!r} is not a ledger file")
        rel = f"{self.ledger_prefix(feature)}{name}"
        sha = self._commit(commit)
        with self._reading():
            return _cat(self.repo, sha, [rel]).get(rel)

    def last_change(self, branch: str, feature: str, *, commit: str | None = None) -> str | None:
        """The committer time (ISO 8601) of the newest commit at the ref that touched
        *branch*'s feature root or *feature*'s ledger root: when the inputs of that feature's
        close-out last moved (spec 2026-12-03 R9); None when no commit touched either."""
        sha = self._commit(commit)
        roots = [r.rstrip("/") for r in (self._root(branch), self.ledger_prefix(feature)) if r]
        with self._reading():
            out = _git(self.repo, ["log", "-1", "--format=%cI", sha, "--", *roots])
        return out.decode().strip() or None

    def feature_file(self, name: str, *, branch: str, commit: str | None = None) -> str | None:
        """The file *name* directly in *branch*'s feature root (`merged.yaml`, R8), or None
        when it is absent; under `repo`, at the tree's top."""
        if not name.strip(".") or unsafe_path(name) or "/" in name:
            raise self._refusal(f"{name!r} is not a file of a feature root")
        rel = f"{self._root(branch)}{name}"
        sha = self._commit(commit)
        with self._reading():
            return _cat(self.repo, sha, [rel]).get(rel)

    def epic_file(self, name: str, *, commit: str | None = None) -> str | None:
        """The file *name* directly in the epic root at the ref (`epics/closed.yaml`, spec
        2026-12-09-epics-off-repo R8), or None when it is absent or the placement is
        `repo`, which has no epic root of its own."""
        if not self.prefix:
            return None
        if not name.strip(".") or unsafe_path(name) or "/" in name:
            raise self._refusal(f"{name!r} is not a file of the epic root")
        rel = f"{self._tree.epics}/{name}"
        sha = self._commit(commit)
        with self._reading():
            return _cat(self.repo, sha, [rel]).get(rel)

    @cached_property
    def _held(self) -> frozenset[str]:
        """Every file below a feature root at the ref's tip, keyed as the repo layout keys
        it (`features/<id>/` dropped); empty under `repo`, whose tree is the checkout's."""
        if not self.prefix:
            return frozenset()
        sha = self._commit(None)
        with self._reading():
            names = _ls(self.repo, sha, self._tree.features)
        return frozenset(self._tree.split(n)[1] for n in names)

    def holds(self, rel: str) -> bool:
        """Whether some feature root at the ref's tip holds the repo-layout path *rel*: how a
        reader of a moved checkout (spec 2026-12-09-quiet-cutover R43) finds a file the
        product branch no longer has. Always False under `repo`."""
        return rel in self._held

    def _default_branch(self) -> str | None:
        ref = self.ref or ""
        return ref.removeprefix("refs/remotes/").split("/", 1)[1] if "/" in ref else None

    def features(self, *, commit: str | None = None) -> list[FeatureRef]:
        """Every feature root at the ref, sorted by id, with the branch its `OWNER` names
        there. Under `repo`, one: the tree itself (id ``""``), owned by the default branch."""
        sha = self._commit(commit)
        if not self.prefix:
            return [FeatureRef("", self._default_branch())]
        with self._reading():
            listed = _ls(self.repo, sha, self._tree.features, recursive=False)
            ids = sorted(self._tree.split(n)[0] for n in listed)
            owners = {self._tree.owner_file(i): i for i in ids}
            texts = _cat(self.repo, sha, list(owners))
        found = {owners[rel]: text.strip().splitlines() for rel, text in texts.items()}
        return [FeatureRef(i, found[i][0] if found.get(i) else None) for i in ids]

    def every(
        self,
        kind: str,
        *,
        commit: str | None = None,
        problems: list[FileProblem] | None = None,
    ) -> dict[str, dict[str, str]]:
        """The files of *kind* per feature id (keyed as `files` keys them); a feature with
        none is left out. Each file comes back migrated in memory to this fr's shape
        (spec 2026-12-09-quiet-cutover R27): a merged feature's root is frozen, so what is
        returned is never what the ref holds. A file that cannot be migrated or parsed, and
        one stamped newer than this fr ("written by a newer fr; upgrade"), fails the read
        with `ViewFileError` naming the feature and the file; a reader passes *problems*
        and gets the other files, the bad one skipped and listed there, never dropped
        unreported (`readable` prints each). A reader gating ONE feature passes *problems*
        too and fails only on that feature's own files (`own_problems`)."""
        out: dict[str, dict[str, str]] = {}
        for fid, files in self._every_raw(kind, commit=commit).items():
            good: dict[str, str] = {}
            for key, text in files.items():
                try:
                    good[key] = _as_current(kind, key, text)
                except Exception as e:  # a migration or a parser of any kind refused this file
                    shown = str(e) if isinstance(e, NewerStamp) else f"{type(e).__name__}: {e}"
                    why = " ".join(shown.split())[:300]
                    if problems is None:
                        raise ViewFileError(
                            f"cannot read {key} of feature {fid or '(the default branch)'} "
                            f"as this fr's {kind} shape: {why}"
                        ) from e
                    problems.append(FileProblem(fid, key, why))
            if good:
                out[fid] = good
        return out

    def readable(self, kind: str, *, commit: str | None = None) -> dict[str, dict[str, str]]:
        """`every(kind)` for a reader of every feature that is informational (a listing, a
        search, a lookup by run): a file it cannot read is skipped, and one line naming
        the feature and the file is printed on stderr for each (`say_skipped`)."""
        problems: list[FileProblem] = []
        out = self.every(kind, commit=commit, problems=problems)
        say_skipped(problems)
        return out

    def _every_raw(self, kind: str, *, commit: str | None = None) -> dict[str, dict[str, str]]:
        sha = self._commit(commit)
        dirs = repo_rels(kind)
        if not self.prefix:
            found = []
            for rel in dirs:
                with self._reading():
                    texts = _cat(self.repo, sha, _ls(self.repo, sha, rel))
                found.append({name.removeprefix(f"{rel}/"): t for name, t in texts.items()})
            got = _first_wins(found)
            return {"": got} if got else {}
        with self._reading():
            names = _ls(self.repo, sha, self._tree.features)
        mine = []
        for name in names:
            fid, below = self._tree.split(name)
            for rank, rel in enumerate(dirs):
                if below.startswith(f"{rel}/"):
                    mine.append((fid, rank, below.removeprefix(f"{rel}/"), name))
        with self._reading():
            texts = _cat(self.repo, sha, [name for *_, name in mine])
        out: dict[str, dict[str, str]] = {}
        for fid, _, key, name in sorted(mine, key=lambda m: m[1]):  # the live root first
            if name in texts:
                out.setdefault(fid, {}).setdefault(key, texts[name])
        return {fid: dict(sorted(files.items())) for fid, files in sorted(out.items())}

    def snapshot(
        self, rels: tuple[str, ...] | list[str], dest: Path, *, branch: str,
        commit: str | None = None,
    ) -> Path:  # fmt: skip
        """Copy *rels* (files or directories, relative to *branch*'s feature root) into
        *dest*, laid out as under `repo`; a path absent at the ref is skipped. *dest* may
        already exist (a caller adds configuration files beside it)."""
        sha = self._commit(commit)
        root = self._root(branch)
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        top = dest.resolve()
        names: list[str] = []
        with self._reading():
            for rel in rels:
                base = f"{root}{rel.strip('/')}"
                names += _ls(self.repo, sha, base)
                names.append(base)  # *rel* may be a file: `_cat` leaves it out when it is not
            texts = _cat(self.repo, sha, names)
        for name, text in texts.items():
            target = (top / name.removeprefix(root)).resolve()
            if not target.is_relative_to(top):
                raise SettingsError(f"{name!r} would land outside {dest}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8", "surrogateescape"))
        return dest

    def materialise(
        self, dest: Path, *, commit: str | None = None, keep: Callable[[str], bool] | None = None
    ) -> Path:
        """Every file of the artifact tree at the ref, written below *dest* as a placement's
        checkout lays it out: `features/…` and `ledger/…` (and any root file) beside each
        other, with the part of the path above them (a stealth target's directory)
        dropped. What a reader that needs FILES (the registry's walkers, the fold) reads
        when no worktree holds them (R24). *keep* says which, by that same layout's path."""
        sha = self._commit(commit)
        base = self._tree.base
        with self._reading():
            names = _ls(self.repo, sha, base)
            if keep is not None:
                names = [n for n in names if keep(n.removeprefix(f"{base}/" if base else ""))]
            texts = _cat(self.repo, sha, names)
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        top = dest.resolve()
        for name, text in texts.items():
            target = (top / name.removeprefix(f"{base}/" if base else "")).resolve()
            if not target.is_relative_to(top):
                raise SettingsError(f"{name!r} would land outside {dest}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8", "surrogateescape"))
        return dest


def say_skipped(problems: Iterable[FileProblem]) -> None:
    """One line on stderr for each file a read across features skipped (p7-r1)."""
    for p in problems:
        print(f"fr: {p.line()}", file=sys.stderr)


def own_problems(problems: Iterable[FileProblem], features: Iterable[str]) -> None:
    """For a reader gating *features*: `ViewFileError` on the first problem of one of them,
    the others printed by `say_skipped` (another feature's bad file never fails it)."""
    wanted = set(features)
    theirs: list[FileProblem] = []
    for p in problems:
        if p.feature in wanted:
            raise ViewFileError(
                f"cannot read {p.key} of feature {p.feature or '(the default branch)'}: {p.why}"
            )
        theirs.append(p)
    say_skipped(theirs)


def view_for(repo_root: Path) -> ArtifactView:
    """The view of the checkout at *repo_root*. Reads the placement without creating
    anything (`paths.outside_repo`): no `fr` worktree, no tracking sync."""
    root = Path(repo_root)
    placement = paths.outside_repo(root)
    if placement == paths.QUIET:
        return ArtifactView(paths.QUIET, root, paths.MEMORY_REF, TodayTree(paths.QUIET).features)
    if placement == paths.STEALTH:
        from fr.placement import stealth

        found = stealth.marker_tracking(root)
        assert found is not None  # `outside_repo` read the same marker
        tracking, target = found
        return ArtifactView(
            paths.STEALTH,
            stealth.worktree_path(root, tracking),
            stealth._remote_ref(tracking),
            TodayTree(paths.STEALTH, target).features,
        )
    from fr.placement.merged import default_ref

    ref, _ = default_ref(root)
    return ArtifactView(paths.REPO, root, ref, "")
