"""Merged status outside `repo` (spec 2026-11-04-repo-feature-settings R17's quiet and
stealth clause, R25; plan 2026-11-12-placement-resolver phase 5).

Under `repo` a feature is merged when its fragments are on the default ref. Under quiet
and stealth the default ref holds no fr file (R23, R24), so a feature's merged status
and its ORDER come from its code branch's merge into the product's default ref.

- **Its own commits.** A feature root names its branch in `OWNER` and, written by the
  same first fr commit, the product commit the branch stood on when it claimed the root
  in `BASE` (its merge base with the default ref). Only commits `BASE` does not contain
  are the feature's: a branch fresh from the default ref, or behind it, has none, and is
  never merged (review p5-r1). A root with no `BASE` (claimed before fr wrote one) is
  merged only through the forge, and says so.
- **Its heads.** The branch's live refs in the product repository (`refs/heads/<b>`,
  `refs/remotes/<remote>/<b>`, the remote the default ref names) plus the heads fr
  recorded for it: `HEADS` (one sha a line, appended by `fr push`) and the product heads
  stealth recorded per run (`<run-id>.stealth.json`). The recorded ones are owned
  evidence that outlives the branch's refs (review p5-r3).
- **Merged (git)** iff at least one head holds a commit of the feature's own and is
  reachable from the default ref: a true merge or a fast-forward. **Order**: the
  first-parent commit of the default ref that introduced the earliest such head, ties
  broken by feature id. Monotone: a later commit on the branch, or a deleted branch,
  never un-merges a feature whose recorded head is on the default ref.
- **Merged (forge).** A squash or a rebase merge leaves no head on the default ref; the
  forge's merged PR for the head branch does (review p5-r2, a READ: the stealth forge
  guard blocks writes only). Its merge commit must be on the default ref's first-parent
  line, after `BASE`, which gives the order. Only the callers that may reach a forge pass
  one (`fr archive --branch`, `fr acceptance status`); without it such a feature is
  unmerged, and those commands say why.
- **The cache.** `features/<feature-id>/merged.yaml` is a list of `{merged: <sha>,
  head: <sha>[, pr: <n>]}` records, appended by `fr archive --branch` (R25) and never
  rewritten. A record `fr closeout feature` writes also carries `closeout: true`: only such
  a record says the feature is closed out (Test Plan outcomes checked, findings filed),
  which `fr archive --branch`'s does not (review p5-r1). Every reader ignores a key it
  does not know, so the flag reads under every fr. A record agreeing with the truth is a
  cache hit; one disagreeing is ignored with a notice. It never makes a feature merged on
  its own (review p5-r4): a git merge is re-derived from the heads, and a forge merge's
  record (`pr:`) counts only when its head is one fr recorded for the feature and neither
  it nor its merge commit is in `BASE`.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

import yaml

from fr.artifacts import paths

if TYPE_CHECKING:
    from collections.abc import Callable

    from fr.artifacts.view import ViewUnreachable
    from fr.ghclient import GhClient
    from fr.placement.refhistory import Ancestry

MERGED_FILE: Final = "merged.yaml"
"""`<root>/features/<feature-id>/merged.yaml`: the feature's merged-status cache (R25)."""


@dataclass(frozen=True)
class MergedPr:
    """One merged pull request of a head branch, as the forge reports it."""

    number: int
    head: str | None
    merge_commit: str
    labels: tuple[str, ...] | None = None
    """Its labels, the gate ledger (spec 2026-12-03 R6); None when they were not read."""


class MergedPrs(Protocol):
    """The one forge read merged status makes: a head branch's merged PRs."""

    def merged_prs(self, branch: str) -> list[MergedPr]: ...


@dataclass(frozen=True)
class MergedFeature:
    """One merged feature: its id, root, branch, and where it entered the default ref."""

    feature: str
    root: Path
    branch: str | None
    sha: str
    """The first-parent commit of the default ref that introduced the feature."""
    heads: tuple[str, ...]
    position: int
    """*sha*'s index in the default ref's first-parent history, oldest first."""
    cached: bool
    """A `merged:` record already says exactly this (R25's archive is done)."""
    how: str = "git"
    """`git` (a head is on the default ref), `forge` (a merged PR), `record` (a
    corroborated record of an earlier forge read)."""
    pr: int | None = None
    moved_archived: tuple[str, ...] | None = None
    """Set when the feature's last record is the move's (`moved: true`) and agrees: the
    plans it carried from the archive. None for every other feature."""


@dataclass(frozen=True)
class MergedView:
    """Every feature root of a space, split into merged (in merge order) and not."""

    ref: str | None
    features: tuple[MergedFeature, ...]
    unmerged: tuple[str, ...]
    notices: tuple[str, ...]
    forge: str = "not read"
    """What the forge said: `read`, `not read` (no forge was given or asked), or why it
    could not be read."""

    def get(self, feature: str) -> MergedFeature | None:
        return next((f for f in self.features if f.feature == feature), None)

    def no_merge(self, branch: str) -> str:
        """Why *branch* reads unmerged, for the commands that report it."""
        where = self.ref or "the default ref"
        forge = (
            "the forge has no merged PR for it on that line"
            if self.forge == "read"
            else f"the forge was {self.forge}"
        )
        return (
            f"{branch} is not merged into {where}: git found no merge of its own commits "
            f"there (R17), and {forge}. A squash or rebase merge is found only through "
            "the forge's merged PR, so it needs the forge readable"
        )


@dataclass(frozen=True)
class CacheRecord:
    merged: str
    head: str | None
    pr: int | None = None
    closeout: bool = False
    """Written by `fr closeout feature` (`closeout: true`), not by `fr archive --branch`."""
    moved: bool = False
    """Written by `fr placement move` for a feature it found merged but never archived
    (`moved: true`): the record orders the feature for the fold, and the archive is still
    owed, so it does not make the feature archived (rehearse-cutover)."""
    archived: tuple[str, ...] = ()
    """On a `moved` record: the feature's plans the move carried from the archive, which
    owe nothing although the feature is not archived."""


def _names(value: object) -> tuple[str, ...]:
    """A record's `archived:` list: plan names, anything else dropped."""
    if not isinstance(value, list):
        return ()
    return tuple(v for v in value if isinstance(v, str) and v and not paths.unsafe_branch(v))


def merged_file(feature_root: Path) -> Path:
    return Path(feature_root) / MERGED_FILE


def read_cache(feature_root: Path) -> tuple[list[CacheRecord], str | None]:
    """The feature's `merged:` records (oldest first) and a notice when the file is not a
    readable list (a cache that cannot be read is no cache, never a failure)."""
    path = merged_file(feature_root)
    if not path.is_file():
        return [], None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        return [], f"{path}: unreadable merged cache ({e}); ignored"
    return parse_cache(text, str(path))


def parse_cache(text: str, where: str = MERGED_FILE) -> tuple[list[CacheRecord], str | None]:
    """`read_cache` over the file's *text* (read from a checkout, or at a ref through the
    view): the records, oldest first, and a notice when it is not a readable list."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        return [], f"{where}: unreadable merged cache ({e}); ignored"
    if data is None:
        return [], None
    if not isinstance(data, list):
        return [], f"{where}: merged cache is not a list; ignored"
    out: list[CacheRecord] = []
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("merged"), str):
            continue
        head = entry.get("head")
        pr = entry.get("pr")
        out.append(
            CacheRecord(
                entry["merged"].strip(),
                head.strip() if isinstance(head, str) else None,
                pr if isinstance(pr, int) and not isinstance(pr, bool) else None,
                entry.get("closeout") is True,
                entry.get("moved") is True,
                _names(entry.get("archived")),
            )
        )
    return out, None


def record_text(
    sha: str,
    heads: tuple[str, ...],
    pr: int | None = None,
    *,
    closeout: bool = False,
    moved: bool = False,
    archived: tuple[str, ...] = (),
) -> str:
    """The YAML appended for one record: a list item, so the file stays a valid list."""
    lines = [f"- merged: {sha}"]
    if heads:
        lines.append(f"  head: {heads[-1]}")
    if pr is not None:
        lines.append(f"  pr: {pr}")
    if closeout:
        lines.append("  closeout: true")
    if moved:
        lines.append("  moved: true")
    if moved and archived:
        lines.append(f"  archived: [{', '.join(archived)}]")
    return "\n".join(lines) + "\n"


def _append(path: Path, text: str) -> Path:
    before = path.read_text(encoding="utf-8") if path.is_file() else ""
    if before and not before.endswith("\n"):
        before += "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(before + text, encoding="utf-8")
    return path


def append_record(
    feature_root: Path,
    sha: str,
    heads: tuple[str, ...],
    *,
    pr: int | None = None,
    closeout: bool = False,
) -> Path:
    """Append one `merged:` record to the feature's cache (R25: append-only); *closeout*
    marks the close-out's own record."""
    return _append(merged_file(feature_root), record_text(sha, heads, pr, closeout=closeout))


_FULL_SHA: Final = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
"""A full SHA-1 or SHA-256 commit id: the only thing BASE, HEADS and a stealth
placement file's `product_head` may hold. They are input from whoever can push to the
placement's repo and reach git argv, so anything else is dropped (lens l-security-r2)."""


def is_full_sha(text: str) -> bool:
    return bool(_FULL_SHA.fullmatch(text))


def _sha_lines(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return []
    return [line.strip() for line in text.splitlines() if is_full_sha(line.strip())]


def base_of(feature_root: Path) -> str | None:
    """The product commit the feature claimed its root from (`BASE`), or None."""
    found = _sha_lines(Path(feature_root) / paths.FEATURE_BASE)
    return found[0] if found else None


def recorded_heads(feature_root: Path) -> list[str]:
    """The product heads `fr push` recorded for the feature (`HEADS`), oldest first."""
    return list(dict.fromkeys(_sha_lines(Path(feature_root) / paths.FEATURE_HEADS)))


def record_head(feature_root: Path, sha: str) -> Path | None:
    """Append *sha* to the feature's `HEADS` (append-only); the file when it changed,
    None when it already held *sha*."""
    if sha in recorded_heads(feature_root):
        return None
    return _append(Path(feature_root) / paths.FEATURE_HEADS, f"{sha}\n")


def _stealth_heads(feature_root: Path) -> list[str]:
    from fr.placement.stealth import PLACEMENT_SUFFIX

    runs = paths.below(feature_root, "run")
    out: list[str] = []
    if not runs.is_dir():
        return out
    for p in sorted(runs.glob(f"*{PLACEMENT_SUFFIX}")):
        try:
            head = json.loads(p.read_text()).get("product_head")
        except OSError, ValueError, AttributeError:
            continue
        if isinstance(head, str) and is_full_sha(head):
            out.append(head)
    return out


def owned_heads(feature_root: Path) -> list[str]:
    """Every head fr itself recorded for the feature: `HEADS`, then stealth's."""
    return list(dict.fromkeys([*recorded_heads(feature_root), *_stealth_heads(feature_root)]))


class _Git:
    """Read-only git in one repository."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def out(self, *args: str) -> str | None:
        from fr.git import GitUnavailableError, git_answer

        try:
            done = git_answer(self.root, *args)
        except GitUnavailableError:
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    def commit(self, rev: str) -> str | None:
        return self.out("rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}") or None

    def is_ancestor(self, a: str, b: str) -> bool:
        from fr.git import GitUnavailableError, git_answer

        try:
            return git_answer(self.root, "merge-base", "--is-ancestor", a, b).returncode == 0
        except GitUnavailableError:
            return False


def default_ref(product_root: Path) -> tuple[str | None, str | None]:
    """(`refs/remotes/<remote>/<branch>`, None) or (None, why there is none)."""
    from fr.git import GitRefusal, GitUnavailableError, remote_default_ref

    try:
        named = remote_default_ref(Path(product_root))
    except GitUnavailableError as e:
        return None, f"cannot establish the default branch: {e}"
    if isinstance(named, GitRefusal):
        return None, f"cannot establish the default branch: {named.reason}"
    if named is None:
        return None, "no default ref (no remote, or none fetched): no feature is merged"
    return f"refs/remotes/{named}", None


def remote_of(ref: str) -> str:
    """The remote a `refs/remotes/<remote>/<branch>` ref names (review p5-r6)."""
    return ref.removeprefix("refs/remotes/").split("/", 1)[0]


def _live_heads(refs: Mapping[str, str], branch: str | None, remote: str) -> list[str]:
    """The commits the feature's branch names, local then remote, from *refs* (every
    branch ref, read once per view: a moved feature's `moved/...` branch never exists,
    and asking git twice per root cost ~27 s of one `fr debt` after the move)."""
    out: list[str] = []
    if branch:
        for ref in (f"refs/heads/{branch}", f"refs/remotes/{remote}/{branch}"):
            sha = refs.get(ref)
            if sha and sha not in out:
                out.append(sha)
    return out


def has_remote_branch(product_root: Path, ref: str, branch: str) -> bool:
    """Whether *branch* still names a commit on the remote *ref* (the default ref) names:
    positive evidence that a feature is in flight. A local branch proves nothing (one left
    behind after a merge), and a deleted remote branch (a squash merge the forge cleaned up)
    no longer gives it."""
    return f"refs/remotes/{remote_of(ref)}/{branch}" in _branch_refs(_Git(product_root))


def _branch_refs(git: _Git) -> dict[str, str]:
    """Every local and remote-tracking branch ref and the commit it names, in one read."""
    listed = git.out(
        "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/remotes"
    )
    out: dict[str, str] = {}
    for line in (listed or "").splitlines():
        sha, _, name = line.partition(" ")
        if sha and name:
            out[name] = sha
    return out


@dataclass
class _Line:
    """The default ref's first-parent line and all it holds, read once per view: no root is
    judged by a git call of its own (rehearse-cutover: 25,000 calls made one `fr debt` take
    six minutes; gh#2024)."""

    git: _Git
    ref: str
    graph: Ancestry
    refs: dict[str, str] = field(default_factory=dict)
    """Every branch ref and its commit (`_branch_refs`), read once per view."""
    known: dict[str, str | None] = field(default_factory=dict)
    """`_Git.commit` of the recorded and live shas the default ref does not hold."""

    @property
    def history(self) -> list[str]:
        return self.graph.line

    @property
    def index(self) -> dict[str, int]:
        return self.graph.index

    def holds(self, sha: str, base: str) -> bool:
        """*base* holds the commit *sha*. Git is asked only about a base whose history could
        not be read with the others (`Ancestry.beyond`)."""
        told = self.graph.contains(sha, base)
        return self.git.is_ancestor(sha, base) if told is None else told

    def own(self, sha: str, base: str) -> bool:
        """*sha* is on the default ref and holds a commit *base* does not."""
        return sha in self.graph.entered and not self.holds(sha, base)

    def commit(self, rev: str) -> str | None:
        """`_Git.commit`, answered from what was read when it was."""
        if rev in self.graph.entered:
            return rev
        return self.known[rev] if rev in self.known else self.git.commit(rev)


def _commits(git: _Git, revs: Iterable[str]) -> dict[str, str | None]:
    """`_Git.commit` of each full sha in *revs*, in one process; empty when git cannot say,
    so each is then asked about alone."""
    from fr.git import GitUnavailableError, git_answer

    asked = list(dict.fromkeys(revs))
    if not asked:
        return {}
    query = "".join(f"{r}^{{commit}}\n" for r in asked)
    try:
        done = git_answer(git.root, "cat-file", "--batch-check", stdin=query)
    except GitUnavailableError:
        return {}
    rows = [row.split() for row in done.stdout.splitlines()]
    if done.returncode != 0 or len(rows) != len(asked):
        return {}
    return {r: row[0] if row[1:2] == ["commit"] else None for r, row in zip(asked, rows)}


def _corroborated(line: _Line, rec: CacheRecord, base: str | None, owned: list[str]) -> bool:
    """A forge merge's record counts only on owned evidence (review p5-r4): its head is
    one fr recorded for the feature, its merge commit is on the first-parent line, and
    neither is in the base."""
    if rec.pr is None or rec.head is None or base is None or rec.merged not in line.index:
        return False
    if rec.head not in owned:
        return False
    return not line.holds(rec.merged, base) and not line.holds(rec.head, base)


@dataclass
class _Judge:
    line: _Line
    forge: MergedPrs | None
    notices: list[str]
    forge_state: str = "not read"

    def _forge_hit(self, branch: str, base: str | None) -> tuple[int, MergedPr] | None:
        if self.forge is None:
            return None
        try:
            prs = self.forge.merged_prs(branch)
        except Exception as e:  # a forge failure is "unmerged, and why", never a crash
            self.forge_state = f"unreadable ({type(e).__name__}: {e})"
            return None
        if self.forge_state == "not read":
            self.forge_state = "read"
        hits = [
            (self.line.index[p.merge_commit], p)
            for p in prs
            if p.merge_commit in self.line.index
            and (base is None or not self.line.holds(p.merge_commit, base))
        ]
        return min(hits, key=lambda t: t[0]) if hits else None

    def __call__(self, root: Path, branch: str | None) -> MergedFeature | None:
        fid = root.name
        line = self.line
        cache, problem = read_cache(root)
        if problem:
            self.notices.append(problem)
        base = base_of(root)
        if base is not None and line.commit(base) is None:
            self.notices.append(
                f"{root / paths.FEATURE_BASE}: {base} is not a commit this clone holds; "
                f"{fid}'s own commits cannot be told apart"
            )
            base = None
        owned = owned_heads(root)
        live = _live_heads(line.refs, branch, remote_of(line.ref))
        found: list[tuple[int, str]] = []
        if base is None:
            if live or owned or cache:
                self.notices.append(
                    f"{fid} records no {paths.FEATURE_BASE} (its root was claimed before fr "
                    "wrote one), so git cannot tell its commits from the default ref's: it "
                    "is merged only through the forge's merged PR"
                )
        else:
            for head in dict.fromkeys([*live, *owned]):
                sha = line.commit(head)
                if sha is not None and line.own(sha, base):
                    found.append((line.graph.entered[sha], sha))
        how: str = "git"
        pr: int | None = None
        heads = tuple(sha for _, sha in found)
        pos: int | None = min(p for p, _ in found) if found else None
        if pos is None:
            rec = next((r for r in reversed(cache) if _corroborated(line, r, base, owned)), None)
            if rec is not None and rec.head is not None:
                how, pr, heads, pos = "record", rec.pr, (rec.head,), line.index[rec.merged]
        if pos is None and branch:
            hit = self._forge_hit(branch, base)
            if hit is not None:
                pos, merged_pr = hit
                how, pr = "forge", merged_pr.number
                heads = (merged_pr.head,) if merged_pr.head else ()
        last = cache[-1] if cache else None
        if pos is None:
            if last is not None:
                self.notices.append(
                    f"{merged_file(root)}: `merged: {last.merged}` ignored: {fid}'s branch "
                    f"{branch or '(unknown)'} is not merged into {line.ref} by anything fr "
                    "can verify (a cache, never the truth)"
                )
            return None
        sha = line.history[pos]
        agrees = last is not None and last.merged == sha
        cached = agrees and last is not None and not last.moved  # a move's record: unarchived
        if last is not None and not agrees:
            self.notices.append(
                f"{merged_file(root)}: `merged: {last.merged}` ignored: {fid} entered "
                f"{line.ref} at {sha} (a cache, never the truth)"
            )
        moved = last.archived if agrees and last is not None and last.moved else None
        return MergedFeature(fid, root, branch, sha, heads, pos, cached, how, pr, moved)


def merged_features(
    space: paths.ArtifactSpace, product_root: Path, *, forge: MergedPrs | None = None
) -> MergedView:
    """Every feature root of *space*, merged (ordered by R17) or not, judged against the
    default ref of the product repository at *product_root*; *forge* finds squash and
    rebase merges. Under `repo` there are no feature roots to judge: an empty view."""
    if space.placement == paths.REPO:
        return MergedView(None, (), (), ())
    roots = list(paths.feature_roots(space))
    ref, why = default_ref(product_root)
    if ref is None:
        return MergedView(None, (), tuple(r.name for r in roots), (why,) if why and roots else ())
    git = _Git(product_root)
    tip = git.commit(ref)
    refs = _branch_refs(git)
    key = _view_key(space, product_root, forge, ref, tip, refs, roots)
    if key in _VIEWS:
        return _VIEWS[key]
    from fr.artifacts.view import ViewUnreachable
    from fr.placement.quiet import owner_of
    from fr.placement.refhistory import Ancestry

    if tip is None:
        return MergedView(ref, (), tuple(r.name for r in roots), ())
    try:
        graph = Ancestry.read(Path(product_root), tip)
    except ViewUnreachable as e:
        why = f"cannot read the history of {ref}: no feature is merged ({e})"
        return MergedView(ref, (), tuple(r.name for r in roots), (why,))
    owners = {root: owner_of(space.root, root.name) for root in roots}
    revs = [
        rev
        for root, branch in owners.items()
        for rev in (base_of(root), *owned_heads(root), *_live_heads(refs, branch, remote_of(ref)))
        if rev is not None and rev not in graph.entered
    ]
    known = _commits(git, revs)
    bases = {b for root in roots if (b := base_of(root)) is not None and known.get(b) == b}
    with suppress(ViewUnreachable):  # then git is asked about each
        graph = replace(graph, beside=Ancestry.beyond(Path(product_root), tip, bases))
    line = _Line(git, ref, graph, refs, known)
    default_branch = ref.removeprefix("refs/remotes/").split("/", 1)[-1]

    judge = _Judge(line, forge, [])
    merged: list[MergedFeature] = []
    unmerged: list[str] = []
    for root, branch in owners.items():
        feature = None if branch == default_branch else judge(root, branch)
        if feature is None:
            unmerged.append(root.name)
        else:
            merged.append(feature)
    merged.sort(key=lambda f: (f.position, f.feature))
    view = MergedView(ref, tuple(merged), tuple(unmerged), tuple(judge.notices), judge.forge_state)
    if len(_VIEWS) >= _VIEWS_KEPT:
        _VIEWS.pop(next(iter(_VIEWS)))
    _VIEWS[key] = view
    return view


_VIEWS: dict[tuple[object, ...], MergedView] = {}
"""`merged_features`' answers in this process. One `fr debt` asked twice (the acceptance
fold and the plan sweep), each judging every feature root again: after the move, ~600 of
them (rehearse-cutover). The key holds everything the answer reads, so a write between
two calls (a `merged:` record appended, a branch pushed, the default ref moved) is a
miss, never a stale answer."""
_VIEWS_KEPT: Final = 8


def _view_key(
    space: paths.ArtifactSpace,
    product_root: Path,
    forge: MergedPrs | None,
    ref: str,
    tip: str | None,
    refs: Mapping[str, str],
    roots: list[Path],
) -> tuple[object, ...]:
    """What `merged_features` reads: the default ref's tip, every branch ref, the forge it
    may ask (by repository), and each root's bookkeeping files by size and change time
    (`stat` only, no git: the cost this cache saves)."""

    def stamp(p: Path) -> tuple[int, int] | None:
        try:
            st = p.stat()
        except OSError:
            return None
        return (st.st_size, st.st_mtime_ns)

    files = (MERGED_FILE, paths.FEATURE_HEADS, paths.FEATURE_BASE, paths.FEATURE_OWNER)
    bookkeeping = tuple(
        (r.name, tuple(stamp(r / f) for f in files), stamp(paths.below(r, "run"))) for r in roots
    )
    asks = None if forge is None else (type(forge).__qualname__, getattr(forge, "_repo", id(forge)))
    return (
        str(space.root),
        space.placement,
        str(Path(product_root).resolve()),
        asks,
        ref,
        tip,
        tuple(sorted(refs.items())),
        bookkeeping,
    )


# --- the fr commit a merged feature's fragments are frozen at (review p5-r5) --------


def pushed_ref(feature_root: Path, placement: str) -> tuple[Path, str] | None:
    """(the placement repo's toplevel, its pushed ref): `origin/fr` under quiet, the
    tracking branch's remote ref under stealth. A merged feature is read from what was
    PUSHED, never from a host's unpushed commits."""
    source = paths.snapshot_source(feature_root)
    if source is not None:  # a `read_space` copy: the repository it was read from
        return (source.repo, source.ref) if source.ref else None
    top = _Git(feature_root).out("rev-parse", "--show-toplevel")
    if not top:
        return None
    if placement == paths.QUIET:
        return Path(top), paths.MEMORY_REF
    there = _Git(Path(top))
    upstream = there.out("rev-parse", "--symbolic-full-name", "@{upstream}")
    if upstream:
        return Path(top), upstream
    branch = there.out("symbolic-ref", "--short", "HEAD")
    return (Path(top), f"refs/remotes/origin/{branch}") if branch else None


def pushed_refs(roots: Iterable[Path], placement: str) -> dict[Path, tuple[Path, str] | None]:
    """`pushed_ref` of each of *roots*. Feature roots side by side are in one checkout, so git
    is asked once for the directory that holds them (gh#2024); a root that may be a checkout
    of its own (a `.git` in it, a link) is asked about alone."""
    out: dict[Path, tuple[Path, str] | None] = {}
    beside: dict[Path, tuple[Path, str]] = {}
    for root in dict.fromkeys(roots):
        plain = root.is_dir() and not root.is_symlink() and not os.path.lexists(root / ".git")
        if plain and root.parent in beside:
            out[root] = beside[root.parent]
            continue
        found = out[root] = pushed_ref(root, placement)
        if plain and found and root.parent.resolve().is_relative_to(found[0].resolve()):
            beside[root.parent] = found
    return out


def _rel(feature_root: Path, top: Path) -> str:
    source = paths.snapshot_source(feature_root)
    if source is not None:
        return source.rel(feature_root)
    return Path(feature_root).resolve().relative_to(top.resolve()).as_posix()


def frozen_commit(
    feature: MergedFeature, placement: str, product_root: Path
) -> tuple[str | None, str | None]:
    """(the last PUSHED fr commit touching *feature*'s root at or before its merge
    commit's committer time, a notice when there is none). Its fragments are the merged
    ones; anything the feature's path gained later is pending on its branch."""
    from fr.artifacts.view import ViewUnreachable

    try:
        return frozen_commits([feature], placement, product_root)[feature.feature]
    except ViewUnreachable as e:
        return None, (
            f"{feature.feature}: cannot read the fr history its merge is frozen at ({e}); none "
            "of its fragments count as merged"
        )


def frozen_commits(
    features: Iterable[MergedFeature], placement: str, product_root: Path
) -> dict[str, tuple[str | None, str | None]]:
    """Feature id -> `frozen_commit` of each of *features*, from one read of the placement
    branch's history (gh#2024): git's own answer for `git log -1 --before=<the merge's
    committer time> <ref> -- <root>`. A history that cannot be read raises `ViewUnreachable`:
    one failed read must not say of every feature that none of it counts."""
    from fr.placement import refhistory

    asked = list(features)
    times = refhistory.commit_times(Path(product_root), [f.sha for f in asked])
    pushed = pushed_refs([f.root for f in asked], placement)
    tips = {found: _Git(found[0]).commit(found[1]) for found in set(pushed.values()) if found}
    out: dict[str, tuple[str | None, str | None]] = {}
    for f in asked:
        when, found = times.get(f.sha), pushed[f.root]
        if when is None or found is None:
            why = f"{f.feature}: cannot read the fr history its merge is frozen at"
            out[f.feature] = None, why
            continue
        tip, rel = tips[found], _rel(f.root, found[0])
        top, _, entry = rel.rpartition("/")
        sha = refhistory.history(found[0], tip).last(top, entry, when) if tip else None
        out[f.feature] = (
            sha,
            None
            if sha
            else (
                f"{f.feature}: no pushed fr commit of {rel} at or before its merge at "
                f"{f.sha[:12]}; none of its fragments count as merged"
            ),
        )
    return out


def files_at(feature_root: Path, placement: str, commit: str, sub: str) -> dict[str, str]:
    """Every file below *sub* of *feature_root* at the placement repo's *commit*, keyed
    relative to the feature root. A placement repo or a commit that cannot be read raises
    `ViewUnreachable` (review p1-r6): never an empty answer that reads as "no files"."""
    want = (Path(feature_root), commit, sub)
    got = files_at_each([want], placement)[want]
    if isinstance(got, Exception):
        raise got
    return got


At = tuple[Path, str, str]
"""What `files_at` reads: a feature root, a placement commit, a directory below the root."""


def files_at_each(
    wants: Iterable[At], placement: str
) -> dict[At, dict[str, str] | ViewUnreachable]:
    """`files_at` of each of *wants*, or the refusal it raises, so a caller refuses for the one
    it needs. The processes it takes do not depend on how many it is asked for (gh#2024)."""
    from fr.artifacts.view import ViewUnreachable, _cat_each, _ls_each

    out: dict[At, dict[str, str] | ViewUnreachable] = {}
    asked = list(dict.fromkeys(wants))
    pushed = pushed_refs([root for root, _, _ in asked], placement)
    below: dict[Path, list[tuple[At, str]]] = {}  # the repository -> what is read there
    for want in asked:
        found = pushed[want[0]]
        if found is None:
            out[want] = ViewUnreachable(
                f"{want[0]} is in no git repository, so its files at {want[1][:12]} cannot be read"
            )
            continue
        below.setdefault(found[0], []).append((want, _rel(want[0], found[0])))

    def refusal(top: Path, want: At, rel: str, e: ViewUnreachable) -> ViewUnreachable:
        told = ViewUnreachable(
            f"cannot read {rel}/{want[2]} at {want[1][:12]} in {top}: {e}. Fetch the placement "
            "branch and run the command again"
        )
        told.__cause__ = e
        return told

    for top, here in below.items():
        try:
            listed = _ls_each(top, [(commit, rel, sub) for (_, commit, sub), rel in here])
            names = {
                want: [] if isinstance(ls := listed[want[1], rel, want[2]], Exception) else ls
                for want, rel in here
            }
            texts = _cat_each(top, [(want[1], n) for want, _ in here for n in names[want]])
        except ViewUnreachable as e:
            out |= {want: refusal(top, want, rel, e) for want, rel in here}
            continue
        for want, rel in here:
            ls = listed[want[1], rel, want[2]]
            if isinstance(ls, ViewUnreachable):
                out[want] = refusal(top, want, rel, ls)
                continue
            out[want] = {
                n.removeprefix(f"{rel}/"): texts[want[1], n].strip() + "\n"
                for n in ls
                if (want[1], n) in texts
            }
    return out


def moved_cursors(feature_root: Path, placement: str) -> dict[str, dict[str, str]]:
    """Feature id -> {path: text} of the run cursors it held when `fr placement move` made
    its root, for every root the move made, beside *feature_root*.

    The move is one unbroken run of commits, each making one root that already holds
    `merged.yaml` (any other root gains that record after its merge). The first commit that
    does not, or whose parent is not the one before it, ends the move. Read from the commit
    that made each root, so nothing written on the (unreviewed) placement branch afterwards
    adds, hides or changes one, or keeps the rest from being read. A move that was cut short
    and run again later counts only as far as its first run. Raises `ViewUnreachable` when
    the history cannot be read whole: never a shorter list.

    The limit: whoever can push the placement branch can also write a history that looks
    like this one. They can add the passed label by hand too, so it opens nothing new."""
    from fr.artifacts.view import ViewUnreachable, _cat_each, _prefixes

    found = pushed_ref(feature_root, placement)
    if found is None:
        raise ViewUnreachable(f"{feature_root} is in no git repository")
    top, ref = found
    git = _Git(top)
    base = Path(_rel(feature_root, top)).parent.as_posix()
    log = git.out(
        "-c", "core.quotePath=false", "log", "--reverse", "--first-parent", "-m",
        "--no-renames", "--diff-filter=A", "--format=commit %H %P", "--name-only", ref, "--",
        base,
    )  # fmt: skip
    if log is None or git.out("rev-parse", "--is-shallow-repository") != "false":
        raise ViewUnreachable(f"the whole history of {ref} in {top} cannot be read")
    commits: list[tuple[str, str, list[str]]] = []  # (commit, its parents, what it adds)
    for line in log.splitlines():
        if line.startswith("commit "):
            sha, _, parents = line.removeprefix("commit ").partition(" ")
            commits.append((sha, parents, []))
        elif line:
            commits[-1][2].append(line)
    born: dict[str, str] = {}  # each root the move made -> the commit that made it
    files: dict[str, list[str]] = {}
    known: set[str] = set()
    last = ""
    for sha, parents, added in commits:
        split = [p.removeprefix(f"{base}/").split("/", 1) for p in added if p[0] != '"']
        new = {p[0] for p in split if len(p) == 2} - known
        known |= new
        fid = next(iter(new), "")
        if len(new) != 1 or [fid, MERGED_FILE] not in split or (last and parents != last):
            if last:
                break  # the move is over
            continue
        if len(split) != len(added):
            raise ViewUnreachable(f"{sha[:12]} of {ref} adds a name git can only print quoted")
        last, born[fid] = sha, sha
        files[fid] = [p[1] for p in split if p[0] == fid]
    dirs = tuple(f"{d}/" for kind in ("run", "run-archived") for d in _prefixes(kind))
    out: dict[str, dict[str, str]] = {}
    wants: list[tuple[str, str]] = []
    for fid, rels in files.items():
        out[fid] = {}
        wants += [
            (born[fid], f"{base}/{fid}/{r}")
            for r in rels
            if r.startswith(dirs) and r.endswith(".yaml") and ".records/" not in r
        ]
    for (_, path), text in _cat_each(top, wants).items():
        fid, _, rel = path.removeprefix(f"{base}/").partition("/")
        out[fid][rel] = text
    return out


# --- the forge read (review p5-r2) -----------------------------------------------


class ClientMergedPrs:
    """`MergedPrs` over the `GhClient` adapter: the head branch's merged PRs from this
    repository (a fork's PR of the same branch name is not this feature's), each with
    its merge commit and head. Reads only."""

    def __init__(self, client: GhClient, repo: str) -> None:
        self._client = client
        self._repo = repo

    def with_client(self, wrap: Callable[[GhClient], GhClient]) -> ClientMergedPrs:
        """The same read over `wrap(client)` (`fr archive --dry-run`'s preview forge)."""
        return ClientMergedPrs(wrap(self._client), self._repo)

    def merged_prs(self, branch: str) -> list[MergedPr]:
        out: list[MergedPr] = []
        for pr in self._client.list_prs_by_head(self._repo, branch):
            merged = pr.get("mergedAt") or str(pr.get("state") or "").upper() == "MERGED"
            if not merged or pr.get("isCrossRepository") or pr.get("headRefName") != branch:
                continue
            number = int(pr["number"])
            view = self._client.pr_view(self._repo, number)
            commit = str(view.get("merge_commit") or "")
            if commit:
                head = view.get("head_oid") or pr.get("headRefOid") or None
                read = view.get("labels")
                labels = tuple(str(n) for n in read) if isinstance(read, list) else None
                out.append(MergedPr(number, str(head) if head else None, commit, labels))
        return out


NO_FORGE = "not read (no origin remote names a forge repository)"
"""`forge_for`'s reason when the repo has no forge at all: then git is the only record of
a merge there is, so git finding none is "not merged", never "cannot tell"."""


def forge_for(product_root: Path) -> tuple[MergedPrs | None, str]:
    """The forge merged status may read for *product_root*, or (None, why not). Never
    raises: a forge that cannot be built is "not read", and the caller says so;
    `NO_FORGE` when the origin names no forge repository at all."""
    from fr import _hosts

    slug = _hosts.origin_slug(Path(product_root))
    if not slug:
        return None, NO_FORGE
    try:
        from fr.hostclient import client_for

        client = client_for(Path(product_root))
    except Exception as e:
        return None, f"not read ({type(e).__name__}: {e})"
    return ClientMergedPrs(client, slug), ""


__all__ = [
    "MERGED_FILE",
    "NO_FORGE",
    "CacheRecord",
    "ClientMergedPrs",
    "MergedFeature",
    "MergedPr",
    "MergedPrs",
    "MergedView",
    "append_record",
    "base_of",
    "default_ref",
    "files_at",
    "files_at_each",
    "forge_for",
    "frozen_commit",
    "frozen_commits",
    "merged_features",
    "merged_file",
    "owned_heads",
    "parse_cache",
    "pushed_ref",
    "pushed_refs",
    "read_cache",
    "record_head",
    "recorded_heads",
    "remote_of",
]
