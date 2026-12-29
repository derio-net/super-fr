"""Merged status outside `repo` (spec 2026-11-04-repo-feature-settings R17's quiet and
stealth clause, R25; plan 2026-11-12-placement-resolver phase 5).

Under `repo` a feature is merged when its fragments are on the default ref. Under quiet
and stealth the default ref holds no fr file (R23, R24), so a feature's merged status
and its ORDER come from its code branch's merge into the product's default ref.

- **Its own commits.** A feature's `feature.yaml` names its `branch` and, written by the
  same first fr commit, the product commit that branch stood on then, its `base` (the merge
  base with the default ref). Only commits the `base` does not contain are the feature's: a
  branch fresh from the default ref, or behind it, has none, and is never merged (review
  p5-r1). A feature with no `base` (claimed before fr wrote one) is merged only through the
  forge, and says so.
- **Its heads.** The branch's live refs in the product repository (`refs/heads/<b>`,
  `refs/remotes/<remote>/<b>`, the remote the default ref names) plus the heads fr
  recorded for it: the `heads` of `feature.yaml` (appended by `fr push`; after the merge, a
  `head` in its merge records) and the product heads stealth recorded in a run's `heads.json`. The
  recorded ones are owned evidence that outlives the branch's refs (review p5-r3). Those on
  the default ref are evidence of the merge, in no promised order: which one landed is
  `MergedFeature.landed_head`, never a position among them.
- **Merged (git)** iff at least one head holds a commit of the feature's own and is
  reachable from the default ref: a true merge or a fast-forward. **Order**: the
  first-parent commit of the default ref that introduced the earliest such head, ties
  broken by feature id. Monotone: a later commit on the branch, or a deleted branch,
  never un-merges a feature whose recorded head is on the default ref.
- **Merged (forge).** A squash or a rebase merge leaves no head on the default ref; the
  forge's merged PR for the head branch does (review p5-r2, a READ: the stealth forge
  guard blocks writes only). Its merge commit must be on the default ref's first-parent
  line, after the `base`, which gives the order. Only the callers that may reach a forge pass
  one (`fr archive --branch`, `fr acceptance status`); without it such a feature is
  unmerged, and those commands say why.
- **The cache.** A feature's `after-merge/merged.yaml` is a list of `{merged: <sha>,
  head: <sha>, landed: true[, pr: <n>]}` records, appended by `fr archive --branch` (R25) and
  never rewritten. One whose landed head cannot be told has `evidence: [<sha>, ...]` in place
  of `head` and `landed`; an older one has a `head` alone, which landed only when a `pr` is
  beside it. A record `fr closeout feature` writes also carries `closeout: true`: only such
  a record says the feature is closed out (Test Plan outcomes checked, findings filed),
  which `fr archive --branch`'s does not (review p5-r1). Every reader ignores a key it
  does not know, so the flag reads under every fr. A record agreeing with the truth is a
  cache hit; one disagreeing is ignored with a notice. It never makes a feature merged on
  its own (review p5-r4): a git merge is re-derived from the heads, and a forge merge's
  record (`pr:`) counts only when its head is one fr recorded for the feature and neither
  it nor its merge commit is in the `base`.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, TypedDict

import yaml

from fr.artifacts import paths
from fr.artifacts.bookkeeping import Bookkeeping, append, bookkeeping_in, shown_item
from fr.yamlio import load_foreign

if TYPE_CHECKING:
    from fr.artifacts.layout import Feature, Layout
    from fr.artifacts.view import ViewUnreachable
    from fr.ghclient import GhClient
    from fr.placement.old_layout import OldLayout
    from fr.placement.refhistory import Ancestry

"""`<feature>/after-merge/merged.yaml`: the feature's merged-status cache (R25)."""


@dataclass(frozen=True)
class MergedPr:
    """One merged pull request of a head branch, as the forge reports it."""

    number: int
    head: str | None
    merge_commit: str
    labels: tuple[str, ...] | None = None
    """Its labels as the forge has them; None when they were not read. Whoever reads a gate from
    them asks `LabelledPrs.vouched_passes` which pass labels count."""


class MergedPrs(Protocol):
    """The one forge read merged status makes: a head branch's merged PRs."""

    def merged_prs(self, branch: str) -> list[MergedPr]: ...


class LabelledPrs(MergedPrs, Protocol):
    """`MergedPrs` that also says which pass labels of one of them count."""

    def vouched_passes(self, pr: MergedPr) -> Sequence[str]: ...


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
    rows_at: str | None = None
    """The merge its acceptance rows stand at, when that is not its own (`Layout.rows_merged`)."""
    rows_untold: str = ""
    """Why the merge its rows stand at cannot be told; "" when it can. Then `rows_at` is the
    earliest merge known for them, "" for none, and every one of them is owed."""
    adoption_commit: str | None = None
    """Pushed placement snapshot at this branch's merge, when it adopted a waiting spec
    whose original rows already stand at `rows_at`. Only additions belong to this merge."""
    landed_head: str | None = None
    """The head the merge landed at, set only from proof; None when it cannot be told. A forge's
    merge has its PR's, a corroborated record the one it names. A git merge has the second
    parent of the two-parent commit that introduced the feature, when that parent entered there
    and was recorded before any merge record, and no known head of the feature, recorded or
    live, is on the default ref's own line there or later: one that is may have landed by a
    fast-forward, over a merge the branch made. So a branch brought up to the default ref after
    its merge has none, while that ref is there or once fr has recorded its tip."""
    evidence: tuple[str, ...] = ()
    """Those of `heads` that show this merge, in no promised order: the ones recorded before any
    merge record, or, when none is, the ones the merge itself brought in. A live ref or a later
    record may be of another feature of a branch used again."""


Landed = Callable[[str | None, Sequence[str], Sequence["CacheRecord"]], int | None]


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
    index: Mapping[str, int] = field(default_factory=dict, repr=False, compare=False)
    """Each commit of the default ref's first-parent history -> its place, oldest first."""
    entered: Mapping[str, int] = field(default_factory=dict, repr=False, compare=False)
    """Each commit the default ref holds -> the place in `index` of the first that holds it."""
    landed: Landed = field(default=lambda _base, _heads, _records: None, repr=False, compare=False)
    """Where what some version of a feature's bookkeeping says puts its merge (`_Line.landed`)."""
    live: Callable[[str | None], Sequence[str]] = field(
        default=lambda _branch: (), repr=False, compare=False
    )
    """The commits that a branch of the product names now, here and on the remote."""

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
    landed: bool = False
    """Its `head` is proven to be the one that landed (`landed: true`)."""
    evidence: tuple[str, ...] = ()
    """The known heads that show the merge, on a record that cannot tell which one landed."""

    @property
    def landed_head(self) -> str | None:
        """The head the merge landed at; None when the record does not prove it."""
        return self.head if self.landed or self.pr is not None else None

    @property
    def known(self) -> tuple[str, ...]:
        """Every head the record names, landed or not."""
        return (*((self.head,) if self.head is not None else ()), *self.evidence)


def _names(value: object) -> tuple[str, ...]:
    """A record's `archived:` list: plan names, anything else dropped."""
    if not isinstance(value, list):
        return ()
    return tuple(v for v in value if isinstance(v, str) and v and not paths.unsafe_branch(v))


def _shas(value: object) -> tuple[str, ...]:
    """A record's `evidence:` list: its strings, anything else dropped."""
    if not isinstance(value, list):
        return ()
    return tuple(v.strip() for v in value if isinstance(v, str) and v.strip())


def _book(feature_root: Path) -> Bookkeeping:
    """What fr keeps about the feature in the directory *feature_root*: in the clean layout its
    path says which feature it is; `fr placement move` still makes the old one."""
    from fr.artifacts.clean_layout import CleanBookkeeping
    from fr.artifacts.clean_names import split_id

    root = Path(feature_root)
    if split_id(f"{root.parent.name}-{root.name}") is None:
        return bookkeeping_in(root)
    top = root.parents[2]
    return CleanBookkeeping(root, root.relative_to(top).as_posix(), top)


def merged_file(feature_root: Path) -> Path:
    return _book(feature_root).merge_records


def read_cache(feature_root: Path) -> tuple[list[CacheRecord], str | None]:
    """The feature's `merged:` records (oldest first) and a notice when the file is not a
    readable list (a cache that cannot be read is no cache, never a failure)."""
    return read_records(merged_file(feature_root))


def read_records(path: Path) -> tuple[list[CacheRecord], str | None]:
    """`read_cache` of the file at *path*."""
    if not path.is_file():
        return [], None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        return [], f"{path}: unreadable merged cache ({e}); ignored"
    return parse_cache(text, str(path))


def parse_cache(
    text: str, where: str = shown_item("merged")
) -> tuple[list[CacheRecord], str | None]:
    """`read_cache` over the file's *text* (read from a checkout, or at a ref through the
    view): the records, oldest first, and a notice when it is not a readable list."""
    try:
        data = load_foreign(text)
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
                entry.get("landed") is True,
                _shas(entry.get("evidence")),
            )
        )
    return out, None


class Proof(TypedDict):
    """What a merge's record says of the feature's heads."""

    head: str | None
    landed: bool
    evidence: tuple[str, ...]


def proof(feature: MergedFeature) -> Proof:
    """The landed head of *feature*, or the evidence of its merge when that cannot be told."""
    if feature.landed_head is not None:
        return Proof(head=feature.landed_head, landed=True, evidence=())
    return Proof(head=None, landed=False, evidence=feature.evidence)


def record_text(
    sha: str,
    *,
    head: str | None = None,
    landed: bool = False,
    evidence: Sequence[str] = (),
    pr: int | None = None,
    closeout: bool = False,
    moved: bool = False,
    archived: tuple[str, ...] = (),
) -> str:
    """The YAML appended for one record: a list item, so the file stays a valid list."""
    lines = [f"- merged: {sha}"]
    if head is not None:
        lines.append(f"  head: {head}")
        if landed:
            lines.append("  landed: true")
    if evidence:
        lines.append(f"  evidence: [{', '.join(evidence)}]")
    if pr is not None:
        lines.append(f"  pr: {pr}")
    if closeout:
        lines.append("  closeout: true")
    if moved:
        lines.append("  moved: true")
    if moved and archived:
        lines.append(f"  archived: [{', '.join(archived)}]")
    return "\n".join(lines) + "\n"


def append_record(
    feature_root: Path,
    sha: str,
    *,
    head: str | None = None,
    landed: bool = False,
    evidence: Sequence[str] = (),
    pr: int | None = None,
    closeout: bool = False,
) -> Path:
    """Append one `merged:` record to the feature's cache (R25: append-only); *closeout*
    marks the close-out's own record."""
    text = record_text(sha, head=head, landed=landed, evidence=evidence, pr=pr, closeout=closeout)
    return append(merged_file(feature_root), text)


def base_of(feature_root: Path) -> str | None:
    """The product commit the feature stood on when its directory was made (`base`), or None."""
    return _book(feature_root).base


def recorded_heads(feature_root: Path) -> list[str]:
    """The product heads `fr push` recorded for the feature (`heads`), oldest first."""
    return list(_book(feature_root).heads)


def record_head(feature_root: Path, sha: str) -> Path | None:
    """Append *sha* to the feature's `heads` (append-only); the file when it changed,
    None when it already held *sha*."""
    return _book(feature_root).add_head(sha)


class _Git:
    """Read-only git in one repository."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def out(self, *args: str) -> str | None:
        said = self.lines(*args)
        return None if said is None else "\n".join(said).strip()

    def lines(self, *args: str) -> list[str] | None:
        """git's own lines: a name anyone may have pushed holds other line separators, other
        spaces and bytes that are no text."""
        from fr.git import GitUnavailableError, git_answer

        try:
            done = git_answer(self.root, *args, errors="surrogateescape")
        except GitUnavailableError:
            return None
        return done.stdout.split("\n") if done.returncode == 0 else None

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


def _branch_refs(git: _Git, *, strict: bool = False) -> dict[str, str]:
    """Every local and remote-tracking branch ref and the commit it names, in one read."""
    listed = git.lines(
        "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/remotes"
    )
    if strict and listed is None:
        from fr.artifacts.view import ViewUnreachable

        raise ViewUnreachable("cannot read product branch refs for dispatch")
    out: dict[str, str] = {}
    for line in listed or ():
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

    def landed(
        self, base: str | None, heads: Sequence[str], records: Sequence[CacheRecord]
    ) -> int | None:
        """Where on the line a feature merged by *base*, *heads* and its merge *records* alone,
        judged as `_Judge` does: the first of its heads, else the last record they bear out."""
        if base is None or self.commit(base) is None:
            return None
        found = [self.graph.entered[h] for h in heads if self.own(h, base)]
        if found:
            return min(found)
        owned = list(heads)
        said = next((r for r in reversed(records) if _corroborated(self, r, base, owned)), None)
        return self.index[said.merged] if said is not None else None

    def merged_parent(
        self, pos: int, recorded: Collection[str], known: Collection[str]
    ) -> str | None:
        """The head of *recorded* that the commit at *pos* merged, by the rule of
        `MergedFeature.landed_head`; *known* is every head of the feature."""
        parents = self.graph.parents[self.history[pos]]
        if len(parents) != 2 or any(self.index.get(h, -1) >= pos for h in known):  # noqa: PLR2004
            return None
        head = parents[1]
        return head if head in recorded and self.graph.entered[head] == pos else None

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

    def __call__(self, feature: Feature, records: str) -> MergedFeature | None:
        """*feature* when it merged; *records* names its file of merge records."""
        from fr.artifacts.clean_layout import late_heads

        fid, root, branch = feature.id, feature.root, feature.branch
        line = self.line
        cache, problem = parse_cache(feature.records or "", records)
        if problem:
            self.notices.append(problem)
        base = feature.base
        if base is not None and line.commit(base) is None:
            self.notices.append(
                f"the base of {fid}: {base} is not a commit this clone holds; "
                f"{fid}'s own commits cannot be told apart"
            )
            base = None
        owned = list(feature.heads)
        live = _live_heads(line.refs, branch, remote_of(line.ref))
        found: list[tuple[int, str]] = []
        if base is None:
            if live or owned or cache:
                self.notices.append(
                    f"{fid} records no base (its root was claimed before fr "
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
        evidence: tuple[str, ...] = ()
        landed: str | None = None
        if pos is not None:
            recorded = set(owned) - set(late_heads(feature.records or ""))
            evidence = tuple(h for h in heads if h in recorded) or tuple(
                h for at, h in found if at == pos
            )
            landed = line.merged_parent(pos, recorded, {*live, *owned})
        else:
            rec = next((r for r in reversed(cache) if _corroborated(line, r, base, owned)), None)
            if rec is not None and (landed := rec.landed_head) is not None:
                how, pr, heads, pos = "record", rec.pr, (landed,), line.index[rec.merged]
        if pos is None and branch:
            hit = self._forge_hit(branch, base)
            if hit is not None:
                pos, merged_pr = hit
                how, pr = "forge", merged_pr.number
                landed = merged_pr.head or None
                heads = (landed,) if landed else ()
        last = cache[-1] if cache else None
        if pos is None:
            if last is not None:
                self.notices.append(
                    f"{records}: `merged: {last.merged}` ignored: {fid}'s branch "
                    f"{branch or '(unknown)'} is not merged into {line.ref} by anything fr "
                    "can verify (a cache, never the truth)"
                )
            return None
        sha = line.history[pos]
        agrees = last is not None and last.merged == sha
        cached = agrees and last is not None and not last.moved  # a move's record: unarchived
        if last is not None and not agrees:
            self.notices.append(
                f"{records}: `merged: {last.merged}` ignored: {fid} entered "
                f"{line.ref} at {sha} (a cache, never the truth)"
            )
        moved = last.archived if agrees and last is not None and last.moved else None
        return MergedFeature(fid, root, branch, sha, heads, pos, cached, how, pr, moved,
                             landed_head=landed, evidence=evidence or heads)  # fmt: skip


def merged_features(
    where: paths.ArtifactSpace | Layout | OldLayout,
    product_root: Path,
    *,
    forge: MergedPrs | None = None,
    strict_refs: bool = False,
) -> MergedView:
    """Every feature of *where* (a layout, or the space one is made of), merged (ordered by
    R17) or not, judged against the default ref of the product repository at *product_root*;
    *forge* finds squash and rebase merges. Under `repo` there is no feature to judge: an
    empty view."""
    from fr.artifacts.layout import MERGED, layout_of

    layout = layout_of(where, product_root) if isinstance(where, paths.ArtifactSpace) else where
    if layout.placement == paths.REPO:
        return MergedView(None, (), (), ())
    features = layout.features()
    ids = tuple(f.id for f in features)
    ref, why = default_ref(product_root)
    if ref is None:
        return MergedView(None, (), ids, (why,) if why and features else ())
    git = _Git(product_root)
    tip = git.commit(ref)
    refs = _branch_refs(git, strict=strict_refs)
    key = _view_key(layout, product_root, forge, ref, tip, refs, features)
    if key in _VIEWS:
        return _VIEWS[key]
    from fr.artifacts.view import ViewUnreachable
    from fr.placement.refhistory import Ancestry

    if tip is None:
        return MergedView(ref, (), ids, ())
    try:
        graph = Ancestry.read(Path(product_root), tip)
    except ViewUnreachable as e:
        why = f"cannot read the history of {ref}: no feature is merged ({e})"
        return MergedView(ref, (), ids, (why,))
    revs = [
        rev
        for f in features
        for rev in (f.base, *f.heads, *_live_heads(refs, f.branch, remote_of(ref)))
        if rev is not None and rev not in graph.entered
    ]
    known = _commits(git, revs)
    bases = {f.base for f in features if f.base is not None and known.get(f.base) == f.base}
    with suppress(ViewUnreachable):  # then git is asked about each
        graph = replace(graph, beside=Ancestry.beyond(Path(product_root), tip, bases))
    line = _Line(git, ref, graph, refs, known)
    default_branch = ref.removeprefix("refs/remotes/").split("/", 1)[-1]

    judge = _Judge(line, forge, [])
    merged: list[MergedFeature] = []
    unmerged: list[str] = []
    for f in features:
        own = f.branch != default_branch
        feature = judge(f, layout.name_of(layout.after_merge(f.id, MERGED))) if own else None
        if feature is None:
            unmerged.append(f.id)
        else:
            merged.append(feature)
    merged.sort(key=lambda f: (f.position, f.feature))
    view = MergedView(
        ref, tuple(merged), tuple(unmerged), tuple(judge.notices), judge.forge_state, line.index,
        graph.entered, line.landed, lambda branch: _live_heads(refs, branch, remote_of(ref)),
    )  # fmt: skip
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
    layout: Layout | OldLayout,
    product_root: Path,
    forge: MergedPrs | None,
    ref: str,
    tip: str | None,
    refs: Mapping[str, str],
    features: Sequence[Feature],
) -> tuple[object, ...]:
    """What `merged_features` reads: the default ref's tip, every branch ref, the forge it
    may ask (by repository), and each feature's bookkeeping by its stamp (no git: the cost
    this cache saves)."""
    bookkeeping = tuple((f.id, f.stamp) for f in features)
    asks = None if forge is None else (type(forge).__qualname__, getattr(forge, "_repo", id(forge)))
    return (
        str(layout.root),
        layout.placement,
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
    if (moved := paths.moved_holding(feature_root)) is not None:
        return moved.checkout, moved.ref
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
        if plain and found and _checkout_rel(root.parent, found[0]) is not None:
            beside[root.parent] = found
    return out


def _checkout_rel(path: Path, top: Path) -> Path | None:
    """Resolve links before testing containment. Git and the caller can spell the same
    checkout differently (#2122); only the checkout ancestor must exist, not a ledger
    we are looking up in history. Keep the spelling of every component below it."""
    try:
        path = Path(os.path.realpath(path, strict=os.path.ALLOW_MISSING))
        top = top.resolve(strict=True)
        depth = len(path.parts) - len(top.parts)
        if depth < 0 or not top.is_dir():
            return None
        ancestor = path.parents[depth - 1] if depth else path
        if ancestor == top or ancestor.samefile(top):
            return path.relative_to(ancestor)
    except OSError:
        return None
    return None


def _rel(feature_root: Path, top: Path) -> str:
    from fr.artifacts.view import ViewUnreachable

    source = paths.snapshot_source(feature_root)
    if source is not None:
        return source.rel(feature_root)
    rel = _checkout_rel(feature_root, top)
    if rel is None:
        raise ViewUnreachable(f"cannot verify that {feature_root} is in placement checkout {top}")
    return rel.as_posix()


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
    from fr.artifacts.view import ViewUnreachable
    from fr.placement import refhistory

    asked = list(features)
    times = refhistory.commit_times(Path(product_root), [f.sha for f in asked])
    pushed = pushed_refs([f.root for f in asked], placement)
    tips = {found: _Git(found[0]).commit(found[1]) for found in set(pushed.values()) if found}
    out: dict[str, tuple[str | None, str | None]] = {}
    for f in asked:
        when, found = times.get(f.sha), pushed[f.root]
        if when is None or found is None:
            what = f"its merge {f.sha[:12]}" if when is None else "the pushed placement branch"
            raise ViewUnreachable(f"{f.feature}: {what} cannot be read here")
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
    wants: Iterable[At],
    placement: str,
    *,
    keep: Callable[[At, str], bool] = lambda _want, _name: True,
) -> dict[At, dict[str, str] | ViewUnreachable]:
    """`files_at` of each of *wants*, or the refusal it raises, so a caller refuses for the one
    it needs. The processes it takes do not depend on how many it is asked for (gh#2024).
    *keep*: which of a want's files are read, by their name below its directory."""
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
        try:
            rel = _rel(want[0], found[0])
        except ViewUnreachable as e:
            out[want] = e
            continue
        below.setdefault(found[0], []).append((want, rel))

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
                want: []
                if isinstance(ls := listed[want[1], rel, want[2]], Exception)
                else [n for n in ls if keep(want, n.removeprefix(f"{rel}/"))]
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

    def merged_prs(self, branch: str, *, strict: bool = False) -> list[MergedPr]:
        out: list[MergedPr] = []
        rows = self._client.list_prs_by_head(self._repo, branch)
        if strict and len(rows) >= 100:  # noqa: PLR2004 - gh.list_prs_by_head's cap
            raise ValueError(f"{branch}: potentially incomplete merged PR listing")
        for pr in rows:
            if strict and (
                not isinstance(pr, dict)
                or pr.get("headRefName") != branch
                or not isinstance(pr.get("isCrossRepository"), bool)
                or str(pr.get("state")).upper() not in ("MERGED", "OPEN", "CLOSED")
            ):
                raise ValueError(f"{branch}: incomplete PR evidence")
            merged = pr.get("mergedAt") or str(pr.get("state") or "").upper() == "MERGED"
            if not merged or pr.get("isCrossRepository") or pr.get("headRefName") != branch:
                continue
            number = int(pr["number"])
            view = self._client.pr_view(self._repo, number)
            if strict and (not isinstance(view, dict) or view.get("state") != "MERGED"):
                raise ValueError(f"{branch}: unconfirmed merge for PR #{number}")
            commit = str(view.get("merge_commit") or "")
            if strict and not commit:
                raise ValueError(f"{branch}: no merge commit for PR #{number}")
            if commit:
                head = view.get("head_oid") or pr.get("headRefOid") or None
                read = view.get("labels")
                labels = tuple(str(n) for n in read) if isinstance(read, list) else None
                out.append(MergedPr(number, str(head) if head else None, commit, labels))
        return out

    def vouched_passes(self, pr: MergedPr) -> tuple[str, ...]:
        """The pass labels of *pr* that count (`fr.triage.ops_pre_pass.vouched_passes`), with no
        read when it carries none; raises when that cannot be read."""
        from fr.triage.ops_pre_pass import vouched_passes

        return vouched_passes(self._client, self._repo, pr.number, pr.labels or ())


NO_FORGE = "not read (no origin remote names a forge repository)"
"""`forge_for`'s reason when the repo has no forge at all: then git is the only record of
a merge there is, so git finding none is "not merged", never "cannot tell"."""


def forge_for(product_root: Path) -> tuple[LabelledPrs | None, str]:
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
    "NO_FORGE",
    "CacheRecord",
    "ClientMergedPrs",
    "LabelledPrs",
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
    "parse_cache",
    "proof",
    "pushed_ref",
    "pushed_refs",
    "read_cache",
    "read_records",
    "record_head",
    "recorded_heads",
    "remote_of",
]
