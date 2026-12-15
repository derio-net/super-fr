"""The effective acceptance matrix: a fold over fragments (spec 2026-11-04 R17).

The effective matrix is never stored. It is derived from the fragments under
`docs/acceptance/features/` (`fr.acceptance.fragment`):

1. **Merged.** Every fragment at the default ref's tip contributes its rows. Its
   amendments apply in the order of the first-parent commit of the default ref that
   introduced each one (one `git log --first-parent --reverse` over the fragments);
   ties inside one commit (a merge commit, a squash) break by `base`, then feature
   slug, then list index, so a branch's own sequence on one row across fragments
   applies in the order it was written (plan journal `fold-ties-break-by-base`).
2. **Pending.** A branch's view then adds its own entries not yet on the default
   ref: the working tree's rows and amendments the merged fragments do not carry,
   ordered as one merge commit will order them (by `base`, feature slug, list
   index). An abandoned branch's entries are in no tree the
   fold reads, so they never apply.

Each amendment names the row revision it was written against (`base`); the revision
is the count of amendments applied to the row, plus the ledger ones withheld from it
(a gate's label decides whether those count, never how the row is numbered). A stale base
still applies, and marks the row **contested** until the next amendment based on the
then-current revision.

Git is reached through one injectable runner (`git_runner`), and blobs are read in
`git cat-file --batch` calls, so the call count is constant in history length. The
default ref comes from `fr.git.remote_default_ref`, the helper `fr.settings.load`
resolves it with; with no default ref (no remote, or one never fetched) HEAD's
first-parent history stands in for it, and the result says so in `notices`.
"""

from __future__ import annotations

import copy
import hashlib
import os
import subprocess
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Protocol

from fr.acceptance.fragment import FRAGMENTS_DIR, Amendment, Fragment, SetStatus, parse_fragment
from fr.acceptance.model import (
    DEBT_STATUSES,
    LEVELS,
    AcceptanceError,
    LocalStamp,
    Matrix,
    Row,
)
from fr.acceptance.spelling import DESIGN_SUFFIX, design_slug, renamed_keep, respell

if TYPE_CHECKING:
    from fr.acceptance.ledger_fold import Admission, Position
    from fr.artifacts.paths import ArtifactSpace
    from fr.placement.merged import MergedView

GitRunner = Callable[[Sequence[str], bytes | None], "subprocess.CompletedProcess[bytes]"]
"""`(git args, stdin) -> completed process`, run in the repo being folded."""

FRAGMENTS_REL = FRAGMENTS_DIR.as_posix()
GIT_TIMEOUT_SECONDS = 60.0


class FoldError(AcceptanceError):
    """The fragments cannot be folded: a row defined twice, a pending amendment naming
    an unknown row, a git failure."""


class FoldHistoryError(FoldError):
    """The history the fold needs is not in this clone (a shallow checkout)."""


@dataclass(frozen=True)
class StalePending:
    """A branch's own amendment written against a revision its row has moved past
    (R17's stale base): refused before merge by `check` and `deliver`."""

    row: str
    op: str
    base: int
    revision: int
    """The row's revision when this amendment applies: what `base` should be."""
    path: str
    index: int
    """The amendment's position in its fragment's `amendments:` list."""


@dataclass(frozen=True)
class Awaiting:
    """A row as the fold will read it once the one label it waits for is on the PR."""

    row: Row
    needs: tuple[str, str]
    """The `(gate instance, branch of the merged PR)` whose passed label is missing."""
    owner: str = ""
    """The feature id whose fragment defines the row: whose PR a ledger speaks for..."""
    checked: frozenset[str] = frozenset()
    """...but these, whose own PR's gate checks the row too."""
    claimants: Mapping[str, str] = field(default_factory=dict)
    """The feature id whose PR the waiting change speaks for -> the spec slug of a ledger
    fragment that holds it (what `--feature` takes)."""

    def spoken_by(self, ledger: str | None) -> bool:
        """Whether a change in feature *ledger*'s ledger root waits for the same label."""
        voice = ledger if ledger in self.checked else self.owner
        return ledger is not None and voice in self.claimants


@dataclass(frozen=True)
class Effective:
    """The effective matrix and what the fold learned on the way."""

    matrix: Matrix
    revisions: dict[str, int]
    """Row id -> the count of amendments applied to it, and of ledger ones withheld."""
    contested: frozenset[str]
    """Rows, live or retired, whose last amendment had a stale base (R17): debt."""
    owners: dict[str, str]
    """Row id -> the feature whose fragment created it."""
    retired: tuple[Row, ...]
    pending: tuple[Amendment, ...]
    """The branch's own amendments, applied after every merged one."""
    notices: tuple[str, ...]
    stale_pending: tuple[StalePending, ...] = ()
    """The branch's own amendments whose `base` is not the row's revision when they
    apply (R17): `check` and `deliver` refuse them."""
    awaiting: Mapping[str, tuple[Awaiting, ...]] = field(default_factory=dict)
    """Row id -> the row as it will read, out of debt, once one more gate passes: one reading
    for each gate that alone would do (quiet and stealth, R6). Not in *matrix*: only that
    gate's own check may read it."""


class Admit(Protocol):
    """Whether an amendment recorded after the merge counts
    (`fr.acceptance.ledger_fold.Admission`)."""

    def judges(self, path: str, is_merged: bool) -> bool: ...

    def __call__(
        self,
        path: str,
        amendment: Amendment,
        before: Row,
        after: Row,
        *,
        owner: str | None = ...,
        home: str | None = ...,
        amenders: frozenset[str] = ...,
    ) -> str | None: ...


def _feature_id(path: str) -> str | None:
    """The feature id of a fragment key below `features/<id>/`, else None."""
    from fr.artifacts.paths import FEATURES_DIR

    parts = path.split("/")
    return parts[1] if len(parts) > 2 and parts[0] == FEATURES_DIR else None


def git_runner(root: Path) -> GitRunner:
    """The default runner: one prompt-free, C-locale git call in *root*."""
    from fr.git import _GIT_ENV, git_argv

    def run(args: Sequence[str], stdin: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(
                git_argv(root, *args),
                cwd=root,
                input=stdin,
                capture_output=True,
                timeout=GIT_TIMEOUT_SECONDS,
                env={**os.environ, **_GIT_ENV},
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            raise FoldError(f"cannot run `git {' '.join(args)}`: {e}") from e

    return run


_CACHE: dict[tuple[str, str, str, bool], Effective] = {}
_CACHE_MAX = 64


def clear_fold_cache() -> None:
    """Forget every memoised fold (tests; a long-lived process that rewrites history)."""
    _CACHE.clear()


def _checked(done: subprocess.CompletedProcess[bytes], what: str) -> bytes:
    if done.returncode != 0:
        raise FoldError(f"git {what} failed: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def _merged_ref(root: Path, ref: str | None) -> tuple[str, str | None]:
    """(the ref whose first-parent history is "merged", a notice or None)."""
    if ref is not None:
        return ref, None
    from fr.git import GitRefusal, GitUnavailableError, remote_default_ref

    try:
        named = remote_default_ref(root)
    except GitUnavailableError as e:
        raise FoldError(f"cannot establish the default branch: {e}") from e
    if isinstance(named, GitRefusal):
        raise FoldError(f"cannot establish the default branch: {named.reason}")
    if named is None:
        return "HEAD", (
            "no default ref (no remote, or none fetched): HEAD's first-parent history "
            "stands in for the merged history"
        )
    return f"refs/remotes/{named}", None


def _cat(run: GitRunner, specs: Sequence[str]) -> list[str | None]:
    """Each `<rev>:<path>` (or blob sha) in one `git cat-file --batch`; None when missing."""
    if not specs:
        return []
    out = _checked(run(["cat-file", "--batch"], ("\n".join(specs) + "\n").encode()), "cat-file")
    found: list[str | None] = []
    pos = 0
    for _ in specs:
        nl = out.index(b"\n", pos)
        header = out[pos:nl].decode(errors="replace")
        pos = nl + 1
        if header.endswith((" missing", " ambiguous")):
            found.append(None)
            continue
        size = int(header.rsplit(" ", 1)[1])
        found.append(out[pos : pos + size].decode())
        pos += size + 1
    return found


def _is_fragment_path(path: str) -> bool:
    parent, _, name = path.rpartition("/")
    return parent == FRAGMENTS_REL and name.endswith(".yaml")


def _tip_fragments(run: GitRunner, sha: str) -> dict[str, Fragment]:
    listed = _checked(run(["ls-tree", "-z", sha, "--", f"{FRAGMENTS_REL}/"], None), "ls-tree")
    blobs: list[tuple[str, str]] = []
    for entry in listed.decode().split("\0"):
        if not entry:
            continue
        meta, _, path = entry.partition("\t")
        _, kind, blob = meta.split(" ")
        if kind == "blob" and _is_fragment_path(path):
            blobs.append((path, blob))
    texts = _cat(run, [blob for _, blob in blobs])
    return {
        path: parse_fragment(text, source=path)
        for (path, _), text in zip(blobs, texts, strict=True)
        if text is not None
    }


def _blob_parts(text: str | None) -> tuple[object, list[object]]:
    """(the `feature:`, the raw `amendments:` entries) of a historical blob; lenient,
    because an old revision is only compared, never validated."""
    if text is None:
        return None, []
    import yaml

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return None, []
    if not isinstance(data, dict):
        return None, []
    amendments = data.get("amendments")
    return data.get("feature"), amendments if isinstance(amendments, list) else []


def _merge_raw(primary: list[object], design: list[object]) -> list[object]:
    """Two raw amendment lists merged by `fr.acceptance.spelling.merge_spellings`'s
    order: *primary*'s, then each of *design*'s not identical to a free copy in it."""
    free = list(primary)
    extra: list[object] = []
    for entry in design:
        if entry in free:
            free.remove(entry)
        else:
            extra.append(entry)
    return [*primary, *extra]


def _old_spellings(fragments: dict[str, Fragment]) -> dict[str, str]:
    """Tip `<slug>.yaml` -> the `<slug>-design.yaml` beside it whose history it
    continues (the repair renamed or merged it), when the tip no longer holds that."""
    out: dict[str, str] = {}
    for path in fragments:
        p = PurePosixPath(path)
        old = str(p.with_name(f"{p.stem}{DESIGN_SUFFIX}.yaml"))
        if old not in fragments:
            out[path] = old
    return out


def _introductions(
    run: GitRunner, sha: str, fragments: dict[str, Fragment]
) -> dict[tuple[str, int], int]:
    """(fragment path, amendment index) -> the position, in the default ref's
    first-parent history, of the commit that introduced that amendment."""
    return _introduced_at(run, sha, fragments)[1]


def amendment_heads(root: Path, ref: str) -> dict[str, tuple[int, str]]:
    """Fragment path at *ref* -> (position in *ref*'s first-parent history, sha) of the
    commit that introduced its newest amendment, for every fragment holding one: the
    order the source fold applies amendments in, which `fr placement move` dates a moved
    feature by so the destination fold applies them in the same order."""
    run = git_runner(root)
    sha = _checked(run(["rev-parse", "--verify", f"{ref}^{{commit}}"], None), "rev-parse")
    fragments = _tip_fragments(run, sha.decode().strip())
    if not any(f.amendments for f in fragments.values()):
        return {}
    commits, intro = _introduced_at(run, sha.decode().strip(), fragments)
    newest: dict[str, int] = {}
    for (path, _), pos in intro.items():
        newest[path] = max(pos, newest.get(path, pos))
    return {path: (pos, commits[pos]) for path, pos in newest.items() if pos < len(commits)}


def _introduced_at(
    run: GitRunner, sha: str, fragments: dict[str, Fragment]
) -> tuple[list[str], dict[tuple[str, int], int]]:
    """(the first-parent commits that touched the fragments, oldest first; the
    `_introductions` map, whose positions index that list).

    A tip `<slug>.yaml` is followed through its spelling (spec
    2026-11-17-batch-acceptance-edits R17, review p1-r1): at every commit it and the
    `<slug>-design.yaml` it replaced are ONE fragment, their amendments merged by
    `merge_spellings`'s order, so the repair commit introduces nothing."""
    shallow = _checked(run(["rev-parse", "--is-shallow-repository"], None), "rev-parse")
    if shallow.decode().strip() == "true":
        raise FoldHistoryError(
            "this clone is shallow, and ordering acceptance amendments needs the default "
            "branch's full history: fetch it (`git fetch --unshallow`), or check out with "
            "`fetch-depth: 0` in CI"
        )
    log = _checked(
        run(
            [
                "log",
                "-m",
                "--first-parent",
                "--no-renames",
                "--reverse",
                "--format=commit %H",
                "--name-only",
                sha,
                "--",
                f"{FRAGMENTS_REL}/",
            ],
            None,
        ),
        "log",
    ).decode()
    amended = [p for p, f in fragments.items() if f.amendments]
    olds = {p: o for p, o in _old_spellings(fragments).items() if p in amended}
    names = {p: p for p in amended} | {o: p for p, o in olds.items()}
    commits: list[str] = []
    touched: dict[str, list[int]] = {}
    for line in log.splitlines():
        if line.startswith("commit "):
            commits.append(line.removeprefix("commit ").strip())
        elif line and commits and line in names:
            positions = touched.setdefault(names[line], [])
            if not positions or positions[-1] != len(commits) - 1:
                positions.append(len(commits) - 1)
    specs = [
        (path, pos, name)
        for path in amended
        for pos in touched.get(path, [])
        for name in (path, *((olds[path],) if path in olds else ()))
    ]
    texts = _cat(run, [f"{commits[pos]}:{name}" for _, pos, name in specs])
    parts = {(name, pos): _blob_parts(t) for (_, pos, name), t in zip(specs, texts, strict=True)}
    out: dict[tuple[str, int], int] = {}
    last = max(len(commits) - 1, 0)
    for path in amended:
        history: list[tuple[int, list[object]]] = []
        for pos in touched.get(path, []):
            got = parts[(path, pos)][1]
            if path in olds:
                feature, design = parts[(olds[path], pos)]
                name = PurePosixPath(olds[path]).name
                if isinstance(feature, str) and design_slug(name, feature) is not None:
                    got = _merge_raw(got, design)
            history.append((pos, got))
        tip = history[-1][1] if history else []
        for k in range(len(fragments[path].amendments)):
            # By value, not list position (review pr1408-r8): the (n+1)-th copy of
            # an entry was introduced by the first commit holding n+1 copies of it.
            entry = tip[k] if k < len(tip) else None
            nth = tip[:k].count(entry)
            out[(path, k)] = next((pos for pos, got in history if got.count(entry) > nth), last)
    return commits, out


def _working_fragments(root: Path) -> dict[str, str]:
    """The fragments below *root*, an artifact root (the checkout, or a quiet feature's)."""
    from fr.artifacts.paths import below

    folder = below(root, "acceptance-fragment")
    if not folder.is_dir():
        return {}
    return {
        f"{FRAGMENTS_REL}/{p.name}": p.read_text(encoding="utf-8")
        for p in sorted(folder.glob("*.yaml"))
        if p.is_file()
    }


def _stamp_after(row: Row, amendment: SetStatus) -> LocalStamp | None:
    """The row's `local` stamp after *amendment* (spec 2026-11-14-acceptance-local-status
    §A): a set-status that carries a stamp puts it on the row; one that moves the row
    INTO `local` without a stamp leaves it unstamped, so a stamp never survives the row
    leaving `local`; one that keeps an already-`local` row `local` (a link, a note)
    keeps its stamp, which R5's blob comparison still holds to HEAD (review p1-r1);
    any other status drops it."""
    if amendment.status != "local":
        return None
    if amendment.local is not None:
        return amendment.local
    return row.local if row.status == "local" else None


def apply_amendment(row: Row, amendment: Amendment) -> Row:
    """*row* with *amendment* applied (R16 op semantics, plan journal `fold-op-semantics`)."""
    if amendment.op == "reword":
        update: dict[str, object] = {}
        if amendment.acceptance is not None:
            update["acceptance"] = amendment.acceptance
        if amendment.capability is not None:
            update["capability"] = amendment.capability
        return row.model_copy(update=update)
    if amendment.op == "set-status":
        walks = row.walks + ((amendment.walk,) if amendment.walk is not None else ())
        issues = tuple(dict.fromkeys(row.issues + amendment.issues))
        update = {
            "status": amendment.status,
            "notes": amendment.notes,
            "walks": walks,
            "issues": issues,
            "local": _stamp_after(row, amendment),
        }
        if amendment.verify is not None:
            update["verify"] = amendment.verify
        if amendment.scenario is not None:
            update["scenario"] = amendment.scenario
        return row.model_copy(update=update)
    if amendment.op == "add-level" or amendment.op == "drop-level":
        levels = {lv: tuple(row.levels.get(lv, ())) for lv in LEVELS}
        refs = levels[amendment.level]
        if amendment.op == "add-level":
            levels[amendment.level] = refs if amendment.ref in refs else (*refs, amendment.ref)
        else:
            levels[amendment.level] = tuple(r for r in refs if r != amendment.ref)
        return row.model_copy(update={"levels": levels})
    return row.model_copy(update={"notes": amendment.notes})  # retire


def fold(
    repo_root: Path,
    *,
    ref: str | None = None,
    include_pending: bool = True,
    runner: GitRunner | None = None,
) -> Effective:
    """The effective matrix of *repo_root*.

    *ref* overrides the merged history (default: the default ref, else HEAD);
    *include_pending* adds the working tree's own entries after every merged one.
    Memoised per process on (repo, the ref's commit, the working tree's fragments);
    every call returns its own deep copy."""
    root = Path(repo_root)
    run = runner or git_runner(root)
    merged_ref, notice = _merged_ref(root, ref)
    done = run(["rev-parse", "--verify", "--quiet", f"{merged_ref}^{{commit}}"], None)
    sha = done.stdout.decode().strip() if done.returncode == 0 else ""
    if not sha and merged_ref != "HEAD":
        raise FoldError(f"{merged_ref} does not name a commit")
    working = _working_fragments(root) if include_pending else {}
    digest = hashlib.sha256()
    for path, text in working.items():
        digest.update(f"{path}\0{text}\0".encode())
    key = (str(root.resolve()), sha, digest.hexdigest(), include_pending)
    if key not in _CACHE:
        if len(_CACHE) >= _CACHE_MAX:
            _CACHE.clear()
        _CACHE[key] = _fold(run, sha, working)
    result = copy.deepcopy(_CACHE[key])
    # The merged-ref notice depends on how *ref* was resolved, not on the commit the
    # key names, so it is added per call, never cached (an explicit `ref="HEAD"` at
    # the same sha as a no-remote fallback must not inherit its notice).
    if notice:
        result = replace(result, notices=(notice, *result.notices))
    return result


def fold_texts(working: dict[str, str]) -> Effective:
    """The fold of *working* (repo-relative fragment path → text) alone, as pending
    entries over no merged history: no git, no disk. What a migration validates the
    fragments it is about to write against (R19)."""

    def no_git(args: Sequence[str], stdin: bytes | None) -> subprocess.CompletedProcess[bytes]:
        raise FoldError(f"an in-memory fold runs no git (asked for `git {' '.join(args)}`)")

    return _fold(no_git, "", dict(sorted(working.items())))


def has_fragments(repo_root: Path) -> bool:
    """Whether *repo_root*'s working tree holds at least one fragment: the one
    "this repo keeps acceptance rows" test every reader and hook shares (R19)."""
    from fr.artifacts.paths import search_roots

    # Under quiet and stealth every feature root: the repo keeps rows when any feature does.
    return any(
        (top / FRAGMENTS_DIR).is_dir()
        and any(p.is_file() for p in (top / FRAGMENTS_DIR).glob("*.yaml"))
        for top in search_roots(Path(repo_root), FRAGMENTS_REL, frozen=True)
    )


def load_effective(repo_root: Path, *, ref: str | None = None) -> Matrix:
    """The effective matrix (`effective(...).matrix`); see `effective`."""
    return effective(repo_root, ref=ref).matrix


def default_ref_fold(repo_root: Path) -> Effective | None:
    """The fold of the default ref's history alone, or None when the repo has no
    default ref (no remote, or none fetched): then no row is merged ON a default
    ref, so nothing is held to "a merged row changes only by amendment" (R16)."""
    from fr.git import GitRefusal, GitUnavailableError, remote_default_ref

    if _quiet_root(Path(repo_root)) is not None:
        return None  # R23: a quiet product default ref holds no row (merged status: R25)
    try:
        named = remote_default_ref(Path(repo_root))
    except GitUnavailableError:
        return None
    if named is None or isinstance(named, GitRefusal):
        return None
    return fold(Path(repo_root), ref=f"refs/remotes/{named}", include_pending=False)


@dataclass(frozen=True)
class Held:
    """What a branch behind the default ref holds itself: every row its own fragments
    define, with the refs those fragments give it (batch-ci-evidence-truth R5)."""

    refs: dict[str, frozenset[str]]
    """row id -> the refs the branch's own working-tree fragments give that row."""
    ref: str
    """The default ref the branch is behind, as the user names it (`origin/main`)."""


def held_refs(repo_root: Path) -> Held | None:
    """The refs a branch holds of its own, when it is behind the default ref; else None.

    None (every ref is checked) when there is no default ref, under quiet and stealth
    placement (R23: the product's default ref holds no fragment), when the default ref's
    tip is an ancestor of HEAD, or when git or the fold cannot say: an unanswered question
    never loosens the gate. Otherwise the fold of the working tree's fragments alone, as
    in-memory pending entries (`fold_texts`), mapped row id to its refs. A row or a ref
    the default ref gained since the branch was cut is in none of those, and names paths
    this branch's tree cannot hold."""
    from fr.git import GitRefusal, GitUnavailableError, git_answer, remote_default_ref

    root = Path(repo_root)
    if _quiet_root(root) is not None:
        return None
    try:
        named = remote_default_ref(root)
        if named is None or isinstance(named, GitRefusal):
            return None
        done = git_answer(root, "merge-base", "--is-ancestor", f"refs/remotes/{named}", "HEAD")
    except GitUnavailableError:
        return None
    if done.returncode != 1:
        return None  # an ancestor (not behind), or git could not say (>1)
    try:
        folded = fold_texts(_working_fragments(root))
    except AcceptanceError:
        return None
    return Held(
        refs={r.id: frozenset(r.refs()) for r in folded.matrix.rows},
        ref=str(named),
    )


def effective(repo_root: Path, *, ref: str | None = None, forge: object = None) -> Effective:
    """The fold of *repo_root*: what every reader of acceptance rows reads (spec
    2026-11-04 R17). Every failure is an `AcceptanceError`.

    With *ref*, the fold of that ref's history alone (no pending entries). Without
    it: an empty fold when the working tree has no fragment; the working tree's
    fragments folded in memory when *repo_root* is not the top of a git work tree
    (a bare fixture, an exported tree); else the full fold. *forge* (a
    `fr.placement.merged.MergedPrs`) is what a ledger walk's gate label is read from under
    quiet and stealth (R6); default: the repo's own forge, built only when one is needed."""
    root = Path(repo_root)
    froot = _quiet_root(root)
    if froot is not None:
        # Under quiet and stealth the product's default ref holds no fragment (R23, R24):
        # a feature's merged status and order come from its code branch's merge (R17).
        if ref is not None:
            return _empty()
        return _outside_fold(root, forge=forge)
    if ref is not None:
        return fold(root, ref=ref, include_pending=False)
    working = _working_fragments(root)
    if not working:
        return _empty()
    from fr.git import GitUnavailableError, git_answer

    try:
        top = git_answer(root, "rev-parse", "--show-toplevel")
    except GitUnavailableError:
        return fold_texts(working)
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != root.resolve():
        # Not a work tree, or a directory inside another repo's: the working tree's
        # fragments are all there is.
        return fold_texts(working)
    return fold(root)


def quiet_root(root: Path) -> Path | None:
    """This checkout's feature root when it is not the checkout itself (quiet or
    stealth), else None: the test a reader of the product's own git history asks
    before trusting it to hold fragments."""
    return _quiet_root(root)


def _quiet_root(root: Path) -> Path | None:
    """This checkout's feature root when it is not the checkout itself (quiet), else None."""
    from fr.artifacts.paths import feature_root, read_space

    froot = feature_root(read_space(root))  # a reader: never makes the `fr` worktree (R24)
    return None if froot.resolve() == root.resolve() else froot


def _empty() -> Effective:
    return Effective(
        matrix=Matrix(),
        revisions={},
        contested=frozenset(),
        owners={},
        retired=(),
        pending=(),
        notices=(),
    )


def fold_outside_with(
    root: Path, own: dict[str, str] | None, *, ledger: dict[str, dict[str, str]] | None = None
) -> Effective:
    """The quiet/stealth fold of *root* with this branch's own fragments replaced by
    *own* (fragment path -> text, relative to its feature root; None keeps them): what a
    writer validates the fragments it is about to write against, since another merged
    feature's row is only known to the fold across features (R16, R17). *ledger* (feature
    id -> fragment path -> text, relative to its ledger root) replaces those features'
    ledger fragments, applied after every other ledger amendment (R6)."""
    return _outside_fold(root, own, ledger=ledger)


def fold_feature_tree(
    root: Path, space: ArtifactSpace, tree: Path, *, forge: object = None
) -> Effective:
    """The quiet/stealth fold of *root* as *space*'s feature sees it, that feature's own
    fragments read from *tree* (a copy of its feature root, such as one materialised at an
    artifact pin) instead of its worktree: every merged feature's rows and amendments, then
    the tree's entries as pending. What `fr ops gate` decides a run's ops gap from: the tree
    folded alone does not know a row another feature defines. *forge*: as `effective`."""
    return _outside_fold(root, _working_fragments(tree), space=space, forge=forge)


def fold_of_space(
    root: Path,
    space: ArtifactSpace,
    *,
    forge: object = None,
    only: frozenset[str] | None = None,
) -> Effective:
    """The quiet/stealth fold of the MERGED features below *space* (a placement root with
    no feature of its own), judged against *root*'s default ref: what `fr placement move`
    verifies a destination with before its switch makes it the placement (R27), and what the
    wave driver reads a run's rows from. *forge*: as `effective`. *only*: the feature ids
    whose fragments are folded, for a caller that wants the rows no other feature names;
    which features merged, and which gate holds a row, is still judged among them all."""
    return _outside_fold(root, space=space, forge=forge, only=only)


def _outside_fold(
    root: Path,
    own_texts: dict[str, str] | None = None,
    *,
    space: ArtifactSpace | None = None,
    ledger: dict[str, dict[str, str]] | None = None,
    forge: object = None,
    only: frozenset[str] | None = None,
) -> Effective:
    """The fold under quiet and stealth (R17's clause): every MERGED feature's fragments,
    their amendments in the order `fr.placement.merged` gives the features (the
    first-parent commit of the product's default ref that introduced each), then this
    branch's own entries. A feature never merged contributes to its own branch's view
    only. Keys are `features/<id>/<fragment path>`, so two features' fragments never
    share one.

    A merged feature's fragments are FROZEN at its merge (review p5-r5): read from the
    last pushed fr commit of its path at or before the merge commit
    (`merged.frozen_commit`), never from a worktree, so neither a later amendment nor an
    unpushed local change counts as merged. This branch's own feature, merged or not,
    adds its working tree as pending on top: an amendment made after the merge is
    pending (and stale-checked), an in-place edit of a merged row is kept out with the
    "differs from the merged one" notice.

    Every merged feature's ledger root follows (R6, `fr.acceptance.ledger_fold`): its
    amendments, read at the pushed placement branch, placed by the `fr` commit that added
    each; a gated walk among them counts only with the merged PR's passed label. *ledger*
    replaces the named features' ledger fragments (a writer's validation)."""
    from fr.acceptance.ledger_fold import UNSET, Admission, read_ledgers
    from fr.artifacts.paths import FEATURES_DIR, LEDGER_DIR, feature_root, read_space

    space = space if space is not None else read_space(root)
    commits: dict[str, str | None] = {}
    view, frozen, notices = _merged_outside(root, space, commits, only)
    read = view if only is None else _narrowed(view, only)

    def own() -> dict[str, str]:
        if own_texts is not None:
            return dict(sorted(own_texts.items()))
        return _working_fragments(feature_root(space))

    merged: dict[str, Fragment] = {}
    intro: dict[tuple[str, int], Position] = {}
    for feature in view.features:
        for path, text in frozen.get(feature.feature, {}).items():
            key = f"{FEATURES_DIR}/{feature.feature}/{path}"
            frag = parse_fragment(text, source=key)
            merged[key] = frag
            for k in range(len(frag.amendments)):
                intro[(key, k)] = (feature.position, 0, 0, 0)
    frozen_repos = {frag.repo for frag in merged.values()}
    slugs: dict[str, frozenset[str]] = {}
    for key, frag in merged.items():
        fid = _feature_id(key)
        if fid is not None:
            slugs[fid] = slugs.get(fid, frozenset()) | {frag.feature}
    admit = Admission(
        root, view, UNSET if forge is None else forge,  # type: ignore[arg-type]
        placement=space.placement, frozen=commits,
    )  # fmt: skip
    ledgers, ledger_intro, ledger_notices = read_ledgers(
        root, space, read, repo=next(iter(frozen_repos)) if len(frozen_repos) == 1 else None,
        slugs=slugs, holds_spec=admit.holds_spec, ahead=admit.read_ahead,
    )  # fmt: skip
    notices = (*notices, *ledger_notices)
    for fid, texts in (ledger or {}).items():  # a writer's own, replacing what was read
        for key in [k for k in ledgers if k.startswith(f"{LEDGER_DIR}/{fid}/")]:
            del ledgers[key]
    merged.update(ledgers)
    intro.update({k: v for k, v in ledger_intro.items() if k[0] in ledgers})
    last = max((v for v in intro.values()), default=(0, 0, 0, 0))
    for fid, texts in sorted((ledger or {}).items()):
        for path, text in sorted(texts.items()):
            key = f"{LEDGER_DIR}/{fid}/{path}"
            frag = parse_fragment(text, source=key)
            merged[key] = frag
            for k in range(len(frag.amendments)):
                intro[(key, k)] = (*last[:3], last[3] + 1)
    working: dict[str, str] = {}
    if space.feature is not None:
        working = {f"{FEATURES_DIR}/{space.feature}/{path}": text for path, text in own().items()}
    if not merged and not working:
        return replace(_empty(), notices=notices)
    admit.prefetch(merged, working)
    result = _fold_from(merged, intro, working, admit=admit)
    awaiting = _awaiting(admit, lambda: _fold_from(merged, intro, working, admit=admit))
    return replace(result, notices=(*notices, *result.notices), awaiting=awaiting)


def _awaiting(admit: Admission, refold: Callable[[], Effective]) -> dict[str, tuple[Awaiting, ...]]:
    """The rows that wait for a gate's label, each as *refold* reads it with that one label
    assumed. A whole second fold, never a patch of the first: a walk that a later amendment
    takes back or retires then reads exactly as it will once the gate has passed. A row still
    in debt there, or whose walk a refused change took back, is left out."""
    claims = {rid: frozenset(needs) for rid, needs in admit.claims.items()}
    voices = dict(admit.voices)
    out: dict[str, tuple[Awaiting, ...]] = {}
    for needs in sorted(frozenset().union(*claims.values())):
        admit.assumed = needs
        admit.taken_back.clear()
        try:
            rows = {r.id: r for r in refold().matrix.rows}
        finally:
            admit.assumed = None
        for rid, wanted in claims.items():
            row = rows.get(rid) if needs in wanted else None
            if row is None or rid in admit.taken_back or row.status in DEBT_STATUSES:
                continue
            out[rid] = (*out.get(rid, ()), Awaiting(row, needs, *voices[rid, needs]))
    return out


def _narrowed(view: MergedView, only: frozenset[str]) -> MergedView:
    return replace(view, features=tuple(f for f in view.features if f.feature in only))


def _merged_outside(
    root: Path,
    space: ArtifactSpace,
    commits: dict[str, str | None] | None = None,
    only: frozenset[str] | None = None,
) -> tuple[MergedView, dict[str, dict[str, str]], tuple[str, ...]]:
    """(the merged view, feature id -> its frozen fragment texts, the notices). *commits*
    takes each feature's frozen commit, so a later read of its root need not find it again;
    *only* limits whose texts are read, never the view. Git is asked once for all the
    features, as `_fold` asks it once for all the fragments (gh#2024)."""
    from fr.artifacts.view import ViewUnreachable
    from fr.placement.merged import files_at_each, frozen_commits, merged_features

    placement = space.placement
    view = merged_features(space, root)
    notices = list(view.notices)
    frozen: dict[str, dict[str, str]] = {}
    try:
        found = frozen_commits(view.features, placement, root)
    except ViewUnreachable as e:
        raise FoldError(f"the commits the merged features are frozen at cannot be read: {e}") from e
    if commits is not None:
        commits.update({fid: commit for fid, (commit, _) in found.items()})
    read = (view if only is None else _narrowed(view, only)).features
    at = {f.feature: (f.root, c, FRAGMENTS_REL) for f in read if (c := found[f.feature][0])}
    got = files_at_each(at.values(), placement)
    for feature in read:
        why = found[feature.feature][1]
        if why:
            notices.append(why)
        texts = got[at[feature.feature]] if feature.feature in at else {}
        if isinstance(texts, ViewUnreachable):
            msg = f"{feature.feature}'s merged fragments cannot be read: {texts}"
            raise FoldError(msg) from texts
        frozen[feature.feature] = {p: t for p, t in sorted(texts.items()) if _is_fragment_path(p)}
    return view, frozen, tuple(notices)


def merged_row_ids(
    root: Path, own_rows: frozenset[str], *, current: Effective | None = None
) -> frozenset[str]:
    """The rows R16 holds to "changes only by amendment": those merged on the default
    ref. Under `repo`, the default ref's fold defines them (none without a default ref).
    Under quiet and stealth (R17's clause), every row the fold knows that this branch's
    own fragments (*own_rows*) do not define, plus every row its own feature defined
    when it merged (its fragments frozen at the merge; PR #1437 review F2). *current*
    is the fold of *root* when the caller already has it. Every failure is an
    `AcceptanceError`. The one definition the record engine and `deliver` share."""
    from fr.artifacts.paths import outside_repo

    if outside_repo(root) is None:
        merged = default_ref_fold(root)
        return frozenset(merged.owners) if merged is not None else frozenset()
    fold_now = current if current is not None else effective(root)
    found = frozenset(fold_now.owners) - own_rows
    frozen = own_merged_fragments(root)
    if frozen is not None:
        found |= {r.id for rel, t in frozen[0].items() for r in parse_fragment(t, source=rel).rows}
    return found


def own_merged_fragments(root: Path) -> tuple[dict[str, str], dict[str, str], str] | None:
    """Under quiet and stealth, when this branch's own feature is merged: (its fragments
    frozen at the merge, its working ones, the default ref), keyed relative to the
    feature root. None otherwise. What `check`'s in-place-edit refusal reads (R16)."""
    from fr.artifacts.paths import feature_root, read_space

    if _quiet_root(root) is None:
        return None
    space = read_space(root)
    if space.feature is None:
        return None
    view, frozen, _ = _merged_outside(root, space)
    if view.get(space.feature) is None or view.ref is None:
        return None
    ref = view.ref.removeprefix("refs/remotes/")
    return frozen.get(space.feature, {}), _working_fragments(feature_root(space)), ref


def _fold(run: GitRunner, sha: str, working: dict[str, str]) -> Effective:
    raw = _tip_fragments(run, sha) if sha else {}
    amended = any(f.amendments for f in raw.values())
    raw_intro = _introductions(run, sha, raw) if amended else {}
    # A merged `<slug>-design.yaml` the branch renamed (it holds `<slug>.yaml` and no
    # longer the `-design` file) is read as `<slug>.yaml`, its amendments keeping the
    # position history gave them (spec 2026-11-17-batch-acceptance-edits R17); with
    # no such rename (an unrepaired tip, or no working set) the tip is read as it is.
    merged, moved = respell(raw, keep=renamed_keep(raw, working.keys()))
    intro: dict[tuple[str, int], int] = {}
    for key, pos in raw_intro.items():
        at = moved.get(key, key)
        intro[at] = min(pos, intro.get(at, pos))
    return _fold_from(merged, intro, working)


def _fold_from(
    merged: dict[str, Fragment],
    intro: Mapping[tuple[str, int], int | Position],
    working: dict[str, str],
    *,
    admit: Admit | None = None,
) -> Effective:
    """The fold of *merged* fragments (their amendments ordered by *intro*, the
    introducing position of each `(path, index)`) and the branch's *working* ones.
    *admit* judges a ledger amendment (R6): a reason it does not count is a notice, and the
    amendment is not applied."""
    notices: list[str] = []
    rows: dict[str, tuple[Row, str, int]] = {}  # id -> (row, defining path, index)
    owners: dict[str, str] = {}

    def define(row: Row, path: str, index: int, feature: str) -> None:
        if row.id in rows:
            raise FoldError(f"row {row.id} is defined by both {rows[row.id][1]} and {path}")
        rows[row.id] = (row, path, index)
        owners[row.id] = feature

    for path in sorted(merged):
        for i, row in enumerate(merged[path].rows):
            define(row, path, i, merged[path].feature)

    def at(v: int | Position) -> Position:
        return v if isinstance(v, tuple) else (v, 0, 0, 0)

    ordered = sorted(
        (
            (at(intro[(path, k)]), frag.feature, k, a, path)
            for path, frag in merged.items()
            for k, a in enumerate(frag.amendments)
        ),
        key=lambda t: (t[0], t[3].base, t[1], t[2]),
    )
    # (amendment, its fragment, whether it is merged, its index in the fragment)
    queue: list[tuple[Amendment, str, bool, int]] = [
        (a, path, True, k) for _, _, k, a, path in ordered
    ]

    pending: list[tuple[str, int, Amendment, str]] = []
    pending_rows: list[tuple[Row, str, int, str]] = []
    repos = {path: frag.repo for path, frag in merged.items()}
    for path, text in working.items():
        frag = parse_fragment(text, source=path)
        repos[path] = frag.repo
        for i, row in enumerate(frag.rows):
            known = rows.get(row.id)
            if known is not None and known[1] == path:
                if known[0] != row:
                    notices.append(
                        f"{path}: row {row.id} differs from the merged one; a merged row "
                        "changes only by amendment, so the merged definition is kept"
                    )
                continue
            pending_rows.append((row, path, i, frag.feature))
        base = merged.get(path)
        already = Counter(base.amendments if base else ())
        for k, a in enumerate(frag.amendments):
            if already[a] > 0:
                already[a] -= 1
                continue
            pending.append((frag.feature, k, a, path))
    for row, path, i, feature in pending_rows:
        define(row, path, i, feature)
    # Ordered as the merge of this branch will order them (one commit, a tie):
    # base, then feature slug, then list index (plan journal `fold-ties-break-by-base`).
    pending.sort(key=lambda t: (t[2].base, t[0], t[1]))
    queue += [(a, path, False, k) for _, k, a, path in pending]

    if len(set(repos.values())) > 1:
        listed = ", ".join(f"{p} ({r})" for p, r in sorted(repos.items()))
        raise FoldError(f"fragments disagree on `repo:`: {listed}")

    state = {rid: row for rid, (row, _, _) in rows.items()}
    amenders: dict[str, frozenset[str]] = {}
    for path, frag in merged.items():
        fid = _feature_id(path)
        if fid is not None:
            for a in frag.amendments:
                amenders[a.row] = amenders.get(a.row, frozenset()) | {fid}
    revisions = dict.fromkeys(state, 0)
    contested: set[str] = set()
    retired: dict[str, Row] = {}
    stale: list[StalePending] = []
    for amendment, path, is_merged, index in queue:
        rid = amendment.row
        if rid not in state and rid not in retired:
            if not is_merged:
                raise FoldError(f"{path}: amendment {amendment.op} names unknown row {rid}")
            # A merged entry is immutable, so raising here would leave every reader of
            # the default ref broken with no legal fix: an unknown row has nothing to
            # mark, so it is a notice and the fold goes on.
            notices.append(
                f"{path}: merged amendment {amendment.op} names unknown row {rid}; not applied"
            )
            continue
        if admit is not None and rid in state and admit.judges(path, is_merged):
            # judged from the row BEFORE the amendment (review p4-r1), with the owner's
            # labels (p4-r2)
            why = admit(
                path, amendment, state[rid], apply_amendment(state[rid], amendment),
                owner=_feature_id(rows[rid][1]), home=owners[rid],
                amenders=amenders.get(rid, frozenset()),
            )  # fmt: skip
            if why is not None:
                notices.append(why)
                if is_merged:
                    # It keeps its place in the row's history, so the base of a later one is
                    # right before and after the gate's label lands; and an issue it links is
                    # linked now: a link claims no gate.
                    revisions[rid] += 1
                    if amendment.op == "set-status" and amendment.issues:
                        issues = tuple(dict.fromkeys(state[rid].issues + amendment.issues))
                        state[rid] = state[rid].model_copy(update={"issues": issues})
                continue
        # A retired row keeps R17's base rule (plan journal
        # `fold-retired-rows-keep-the-base-rule`): every amendment naming it, pending
        # or merged, is checked like one on a live row, so a contested retired row is
        # cleared by the next correctly based amendment, and a stale retire is visible.
        stale_base = amendment.base != revisions[rid]
        if stale_base:
            contested.add(rid)
            if not is_merged:
                stale.append(
                    StalePending(
                        row=rid,
                        op=amendment.op,
                        base=amendment.base,
                        revision=revisions[rid],
                        path=path,
                        index=index,
                    )
                )
        else:
            contested.discard(rid)
        revisions[rid] += 1
        if rid in retired:
            if stale_base:
                # R17 "merged anyway" on a row retired meanwhile: counted, contested,
                # and not applied to the retired snapshot.
                notices.append(
                    f"{path}: amendment {amendment.op} names retired row {rid} with a "
                    f"stale base; not applied"
                )
            else:
                retired[rid] = apply_amendment(retired[rid], amendment)
            continue
        state[rid] = apply_amendment(state[rid], amendment)
        if amendment.op == "retire":
            retired[rid] = state.pop(rid)

    def order(rid: str) -> tuple[str, str, int]:
        return (state[rid].capability, owners[rid], rows[rid][2])

    identity = next(iter(repos.values()), None)
    org, _, name = identity.partition("/") if identity else ("", "", "")
    matrix = Matrix(
        org=org or None,
        repo=name or None,
        rows=tuple(state[rid] for rid in sorted(state, key=order)),
    )
    return Effective(
        matrix=matrix,
        revisions=revisions,
        contested=frozenset(contested),
        owners=owners,
        retired=tuple(retired.values()),
        pending=tuple(a for _, _, a, _ in pending),
        notices=tuple(notices),
        stale_pending=tuple(stale),
    )
