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
import subprocess
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Protocol

from fr.acceptance.fragment import Amendment, Fragment, SetStatus, parse_fragment
from fr.acceptance.model import (
    DEBT_STATUSES,
    LEVELS,
    AcceptanceError,
    LocalStamp,
    Matrix,
    Row,
)
from fr.acceptance.spelling import DESIGN_SUFFIX, design_slug, renamed_keep, respell
from fr.artifacts.layout import (
    Layout,
    layout_at,
    layout_for,
    layout_of,
    layout_over,
    repo_rel,
)
from fr.artifacts.paths import REPO, STEALTH, outside_repo

if TYPE_CHECKING:
    from fr.acceptance.ledger_fold import Admission, Position
    from fr.artifacts.paths import ArtifactSpace
    from fr.placement.merged import MergedFeature, MergedView

GitRunner = Callable[[Sequence[str], bytes | None], "subprocess.CompletedProcess[bytes]"]
"""`(git args, stdin) -> completed process`, run in the repo being folded."""

KIND = "acceptance-fragment"
FRAGMENTS_REL = repo_rel(KIND)
"""Where the product branch's own history holds the fragments (the `repo` placement)."""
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
        """Whether a change in feature *ledger*'s `after-merge/` directory waits for the same
        label."""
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
    dropped: tuple[str, ...] = ()
    """The merged features, or their `after-merge/` fragments, the fold could not read and left
    out, each said in *notices* too: what they hold is unknown, so a reader that must fail
    closed refuses on any (R29h)."""


class Admit(Protocol):
    """Whether an amendment recorded after the merge counts
    (`fr.acceptance.ledger_fold.Admission`)."""

    def defines(self, path: str) -> str | None: ...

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


def git_runner(root: Path) -> GitRunner:
    """The default runner: one prompt-free, C-locale git call in *root*."""
    from fr.git import _GIT_ENV, git_argv, git_env

    def run(args: Sequence[str], stdin: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(
                git_argv(root, *args),
                cwd=root,
                input=stdin,
                capture_output=True,
                timeout=GIT_TIMEOUT_SECONDS,
                env=git_env(_GIT_ENV),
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


def _working_fragments(layout: Layout) -> dict[str, str]:
    """The fragments this checkout writes, each named as a message names it."""
    parts: tuple[str | None, ...] = layout.own_parts or (None,)
    return {
        layout.rel(KIND, slug): p.read_text(encoding="utf-8")
        for part in parts
        for slug, p in layout.held(KIND, feature=part).items()
    }


def _base_fragments(root: Path) -> dict[str, Fragment]:
    """The fragments at the merge base of HEAD and the default ref, by repo path; no merge base
    is a `FoldError` naming the fetch."""
    run = git_runner(root)
    ref, _ = _merged_ref(root, None)
    found = run(["merge-base", "HEAD", ref], None)
    if found.returncode != 0:
        raise FoldError(
            f"no common history with {ref}, so this branch's rows cannot be told from the merged "
            "ones: fetch its history (`git fetch --unshallow`) and try again"
        )
    return _tip_fragments(run, found.stdout.decode().strip())


def _since(now: Fragment, then: Fragment | None) -> tuple[Amendment, ...]:
    """The amendments *now* holds beyond *then*, the same fragment at the merge base."""
    return now.amendments[len(then.amendments) if then else 0 :]


def amending_features(root: Path, layout: Layout, row_id: str) -> list[str]:
    """Under `repo`, the feature of each fragment that this checkout's branch amended row
    *row_id* in since the merge base with the default ref, as `branch_row_ids` reads it. Every
    failure is an `AcceptanceError` naming the read."""
    working = [(rel, parse_fragment(text, source=rel))
               for rel, text in _working_fragments(layout).items()]  # fmt: skip
    amending = [(rel, f) for rel, f in working if any(a.row == row_id for a in f.amendments)]
    if not amending:
        return []
    at_base = _base_fragments(root)
    return [f.feature for rel, f in amending
            if any(a.row == row_id for a in _since(f, at_base.get(rel)))]  # fmt: skip


def branch_row_ids(root: Path, layout: Layout) -> frozenset[str]:
    """The rows this checkout's branch adds or amends (spec 2026-12-batch-premerge-ops-coverage
    R7): what a run that emits no spec answers for. Under quiet and stealth, every row its own
    feature's fragments define or amend. Under `repo`, every row a fragment of the working tree
    defines that it did not at the merge base with the default ref, and every row an amendment
    appended since names. Every failure (a fragment that does not parse, no merge base) is an
    `AcceptanceError` naming the read: unknown is never "none"."""
    working = {
        rel: parse_fragment(text, source=rel) for rel, text in _working_fragments(layout).items()
    }
    if not working:
        return frozenset()  # no row at all: no history to ask (p1-r5)
    if layout.placement != REPO:
        return frozenset(
            {r.id for f in working.values() for r in f.rows}
            | {a.row for f in working.values() for a in f.amendments}
        )
    at_base = _base_fragments(root)
    ids: set[str] = set()
    for rel, now in working.items():
        then = at_base.get(rel)
        ids |= {r.id for r in now.rows} - ({r.id for r in then.rows} if then else set())
        ids |= {a.row for a in _since(now, then)}
    return frozenset(ids)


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
    if include_pending and outside_repo(root) is not None:
        raise FoldError(
            f"{root} keeps its artifacts off the product branches: its own fragments are read "
            "by `effective`, never by this fold of the product's history"
        )
    run = runner or git_runner(root)
    merged_ref, notice = _merged_ref(root, ref)
    done = run(["rev-parse", "--verify", "--quiet", f"{merged_ref}^{{commit}}"], None)
    sha = done.stdout.decode().strip() if done.returncode == 0 else ""
    if not sha and merged_ref != "HEAD":
        raise FoldError(f"{merged_ref} does not name a commit")
    working = _working_fragments(layout_at(root)) if include_pending else {}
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


def has_fragments(repo_root: Path, *, layout: Layout | None = None) -> bool:
    """Whether *repo_root*'s working tree holds at least one fragment: the one
    "this repo keeps acceptance rows" test every reader and hook shares (R19)."""
    # Under quiet and stealth every feature: the repo keeps rows when any feature does.
    layout = layout if layout is not None else layout_for(Path(repo_root), read_only=True)
    if any(layout.held(KIND, feature=f.id) for f in layout.features()):
        return True
    from fr.settings import SettingsError

    try:
        return layout.path(KIND, "legacy").is_file()  # in a clean layout it is no feature's
    except SettingsError:  # a checkout of no feature, in a layout where it is one's
        return False


def load_effective(repo_root: Path, *, ref: str | None = None) -> Matrix:
    """The effective matrix (`effective(...).matrix`); see `effective`."""
    return effective(repo_root, ref=ref).matrix


def default_ref_fold(repo_root: Path) -> Effective | None:
    """The fold of the default ref's history alone, or None when the repo has no
    default ref (no remote, or none fetched): then no row is merged ON a default
    ref, so nothing is held to "a merged row changes only by amendment" (R16)."""
    from fr.git import GitRefusal, GitUnavailableError, remote_default_ref

    if outside_repo(Path(repo_root)) is not None:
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
    if outside_repo(root) is not None:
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
        folded = fold_texts(_working_fragments(layout_at(root)))
    except AcceptanceError:
        return None
    return Held(
        refs={r.id: frozenset(r.refs()) for r in folded.matrix.rows},
        ref=str(named),
    )


def effective(
    repo_root: Path,
    *,
    ref: str | None = None,
    forge: object = None,
    layout: Layout | None = None,
) -> Effective:
    """The fold of *repo_root*: what every reader of acceptance rows reads (spec
    2026-11-04 R17). Every failure is an `AcceptanceError`.

    With *ref*, the fold of that ref's history alone (no pending entries). Without
    it: an empty fold when the working tree has no fragment; the working tree's
    fragments folded in memory when *repo_root* is not the top of a git work tree
    (a bare fixture, an exported tree); else the full fold. *forge* (a
    `fr.placement.merged.MergedPrs`) is what a ledger walk's gate label is read from under
    quiet and stealth (R6); default: the repo's own forge, built only when one is needed.
    *layout*: where the artifacts are, when the caller already has it."""
    root = Path(repo_root)
    outside = _quiet_root(root) if layout is None else layout if layout.placement != REPO else None
    if outside is not None:
        # Under quiet and stealth the product's default ref holds no fragment (R23, R24):
        # a feature's merged status and order come from its code branch's merge (R17).
        if ref is not None:
            return _empty()
        return _outside_fold(root, layout=outside, forge=forge)
    if ref is not None:
        return fold(root, ref=ref, include_pending=False)
    working = _working_fragments(layout_at(root))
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


def _quiet_root(root: Path) -> Layout | None:
    from fr.settings import SettingsError

    if outside_repo(root) is None:
        return None
    try:
        return layout_for(root, read_only=True)  # never makes the `fr` worktree (R24)
    except SettingsError as e:
        why = str(e)
        told = "cannot be read" in why
        raise FoldError(why if told else f"the placement branch cannot be read: {why}") from e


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
    id -> fragment path -> text, relative to its `after-merge/` directory) replaces those features'
    ledger fragments, applied after every other ledger amendment (R6)."""
    return _outside_fold(root, own, layout=layout_for(root, read_only=True), ledger=ledger)


def fold_feature_tree(root: Path, layout: Layout, tree: Path, *, forge: object = None) -> Effective:
    """The quiet/stealth fold of *root* as *layout*'s own feature sees it, that feature's own
    fragments read from *tree* (its artifacts laid out as a `repo` checkout names them, such
    as a copy materialised at an artifact pin) instead of its worktree: every merged feature's
    rows and amendments below *layout*, then the tree's entries as pending. What `fr ops gate`
    decides a run's ops gap from: the tree folded alone does not know a row another feature
    defines. A *layout* with no feature of its own is refused (`FoldError`), since the tree's
    entries would belong to nobody. *forge*: as `effective`."""
    if layout.own is None:
        raise FoldError("the fold of one feature's tree needs a layout with that feature")
    held = layout_over(Path(tree), REPO).held(KIND)
    texts = {layout.rel(KIND, slug): p.read_text(encoding="utf-8") for slug, p in held.items()}
    return _outside_fold(root, texts, layout=layout, forge=forge)


def fold_of_space(
    root: Path,
    space: ArtifactSpace | Layout,
    *,
    forge: object = None,
    only: frozenset[str] | None = None,
) -> Effective:
    """The quiet/stealth fold of the MERGED features below *space* (a placement root with
    no feature of its own, or the layout over one), judged against *root*'s default ref: what `fr
    placement move` verifies a destination with before its switch makes it the placement (R27), and
    what the wave driver reads a run's rows from. *forge*: as `effective`. *only*: the feature ids
    whose fragments are folded, for a caller that wants the rows no other feature names; which
    features merged, and which gate holds a row, is still judged among them all. A layout with
    `pins` reads each pinned feature at its pin (`CleanLayout.frozen_commits`)."""
    from fr.artifacts.paths import ArtifactSpace

    layout = layout_of(space, root) if isinstance(space, ArtifactSpace) else space
    return _outside_fold(root, layout=layout, forge=forge, only=only)


def _outside_fold(
    root: Path,
    own_texts: dict[str, str] | None = None,
    *,
    layout: Layout | None = None,
    ledger: dict[str, dict[str, str]] | None = None,
    forge: object = None,
    only: frozenset[str] | None = None,
) -> Effective:
    """The fold under quiet and stealth (R17's clause): every MERGED feature's fragments,
    their amendments in the order `fr.placement.merged` gives the features (the
    first-parent commit of the product's default ref that introduced each), then this
    branch's own entries. A feature never merged contributes to its own branch's view
    only. A fragment's key is its name in the layout (`Layout.name_of`), so two features'
    fragments never share one.

    A merged feature's fragments are FROZEN at its merge (review p5-r5): read from the
    last pushed fr commit of its path at or before the merge commit
    (`Layout.frozen_commits`), never from a worktree, so neither a later amendment nor an
    unpushed local change counts as merged. This branch's own feature, merged or not,
    adds its working tree as pending on top: an amendment made after the merge is
    pending (and stale-checked), an in-place edit of a merged row is kept out with the
    "differs from the merged one" notice.

    Every merged feature's `after-merge/` directory follows (R6, `fr.acceptance.ledger_fold`): its
    amendments, read at the pushed placement branch, placed by the `fr` commit that added
    each; a gated walk among them counts only with the merged PR's passed label. *ledger*
    replaces the named features' ledger fragments (a writer's validation)."""
    from fr.acceptance.ledger_fold import UNSET, Admission, read_ledgers

    layout = layout if layout is not None else layout_for(root, read_only=True)
    found = _merged_outside(root, layout, only)
    view, frozen, notices = found.view, found.frozen, found.notices
    read = view if only is None else _narrowed(view, only)

    merged: dict[str, Fragment] = {}
    intro: dict[tuple[str, int], Position] = {}
    slugs: dict[str, frozenset[str]] = {}
    of: dict[str, MergedFeature] = {}
    for feature in view.features:
        for key, text in frozen.get(feature.feature, {}).items():
            if feature.rows_untold and _readable(text, key) is None:
                continue  # another version of it answers
            merged[key], of[key] = parse_fragment(text, source=key), feature
    owed, said = _owed_untold(merged, of, read, found.versions)
    notices = (*notices, *said)
    for key, frag in merged.items():
        fid = of[key].feature
        slugs[fid] = slugs.get(fid, frozenset()) | {frag.feature}
        split = found.original_count.get(key, len(frag.amendments))
        for k in range(len(frag.amendments)):
            position = of[key].position if k < split else view.index[of[key].sha]
            intro[(key, k)] = (position, 0, 0, 0)
    frozen_repos = {frag.repo for frag in merged.values()}
    admit = Admission(root, view, layout, UNSET if forge is None else forge)  # type: ignore[arg-type]
    dropped = list(found.dropped)
    ledgers, ledger_intro, ledger_notices, lost = read_ledgers(
        root, layout, read, repo=next(iter(frozen_repos)) if len(frozen_repos) == 1 else None,
        slugs=slugs, holds_spec=admit.holds_spec, ahead=admit.read_ahead, dropped=dropped,
    )  # fmt: skip
    notices = (*notices, *ledger_notices)
    owed |= lost
    for key in list(ledgers) if ledger else ():  # a writer's own, replacing what was read
        home = layout.home_of(key)
        if home is not None and home.feature in (ledger or {}):
            del ledgers[key]
    merged.update(ledgers)
    intro.update({k: v for k, v in ledger_intro.items() if k[0] in ledgers})
    last = max((v for v in intro.values()), default=(0, 0, 0, 0))
    for fid, texts in sorted((ledger or {}).items()):
        for path, text in sorted(texts.items()):
            key = layout.name_of(layout.after_merge(fid, KIND, _slug(layout, path)))
            frag = parse_fragment(text, source=key)
            merged[key] = frag
            for k in range(len(frag.amendments)):
                intro[(key, k)] = (*last[:3], last[3] + 1)
    from fr.artifacts.clean_layout import CleanLayout

    working: dict[str, str] = {}
    positions: dict[str, int] = {}
    groups = layout.candidates if isinstance(layout, CleanLayout) else ()
    order = {fid: i for i, group in enumerate(groups) for fid in group}
    if layout.own is not None:
        own = own_texts if own_texts is not None else _working_fragments(layout)
        for path, text in sorted(own.items()):
            slug = _slug(layout, path)
            holder = slug if slug in layout.own_parts else None
            key = layout.name_of(layout.path(KIND, slug, feature=holder))
            working[key] = text
            if len(groups) > 1:
                positions[key] = order[slug]
    if not merged and not working:
        return replace(_empty(), notices=tuple(notices), dropped=tuple(dropped))
    admit.prefetch(merged, working)

    def fold_pending() -> Effective:
        return _fold_from(merged, intro, working, admit=admit, positions=positions)

    result = fold_pending()
    awaiting = _awaiting(admit, fold_pending)
    return replace(
        result,
        notices=(*notices, *result.notices),
        dropped=tuple(dropped),
        contested=result.contested | (owed & result.owners.keys()),
        awaiting={rid: waits for rid, waits in awaiting.items() if rid not in owed},
    )


def _owed_untold(
    merged: dict[str, Fragment],
    of: dict[str, MergedFeature],
    view: MergedView,
    versions: Mapping[str, Mapping[str, Sequence[str]]],
) -> tuple[set[str], list[str]]:
    """(the rows that are owed because nobody can tell the merge their feature's rows stand at,
    a notice per feature that has or had a fragment). *merged* (key -> fragment, *of*: whose)
    holds each as it stood at the earliest merge known; here every other row that a version of
    it ever had joins it, whatever the tip still holds, so that none is lost. Where no merge is
    known, the fragment is its last version. What any version amends of other features may or
    may not have merged, so those rows are owed too. A row that another fragment defines as
    well is the other's: one such feature breaks no read."""
    defined = {r.id for key, frag in merged.items() if not of[key].rows_untold for r in frag.rows}
    owed: set[str] = set()
    said: list[str] = []
    for feature in (f for f in view.features if f.rows_untold):
        held = versions.get(feature.feature, {})
        keys = {*held, *(k for k, f in of.items() if f is feature)}
        here: set[str] = set()
        for key in sorted(keys):
            every = [f for text in held.get(key, ()) if (f := _readable(text, key)) is not None]
            then = merged.get(key)
            if then is None and every:
                kept = {} if not feature.rows_at else {"amendments": ()}
                then = every[0].model_copy(update=kept)
            if then is None:
                continue  # no version of it was ever a fragment
            rows: dict[str, Row] = {}
            for frag in (then, *every):
                for row in frag.rows:
                    rows.setdefault(row.id, row)
                here |= {*rows, *(a.row for a in frag.amendments)}
            mine = tuple(r for rid, r in rows.items() if rid not in defined)
            merged[key], of[key] = then.model_copy(update={"rows": mine}), feature
            defined |= rows.keys()
        if keys:
            said.append(
                f"{feature.feature}: {feature.rows_untold}; each of these counts as contested, so "
                f"as debt, whatever its status says: {', '.join(sorted(here)) or 'none'}"
            )
        owed |= here
    return owed, said


def _readable(text: str, key: str) -> Fragment | None:
    try:
        return parse_fragment(text, source=key)
    except AcceptanceError:
        return None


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


def _slug(layout: Layout, path: str) -> str:
    """The slug of the fragment a writer calls *path* (`Layout.rel`)."""
    found = layout.id_of(path)
    if found is None or found[0] != KIND:
        raise FoldError(f"{path} is no acceptance fragment")
    return found[1]


@dataclass(frozen=True)
class _Merged:
    view: MergedView
    """Its features are those whose ROWS are merged, each where they stand
    (`Layout.rows_merged`), and those of which that cannot be told (`rows_untold`)."""
    frozen: dict[str, dict[str, str]]
    """Feature id -> its frozen fragments' texts by name."""
    versions: dict[str, dict[str, list[str]]]
    """For each feature of `rows_untold`, every text each of its fragments ever had, the newest
    first (`Layout.versions`)."""
    notices: tuple[str, ...]
    dropped: tuple[str, ...] = ()
    """The features none of whose fragments could be read (no frozen commit)."""
    original_count: dict[str, int] = field(default_factory=dict)
    """For an adopted fragment, how many amendments belong to its spec's earlier merge."""


def _adopted_fragment(key: str, original: str, adopted: str | None) -> int:
    """The second freeze may add rows and append amendments, never replace history.
    Apply the same immutability rule as the pre-merge check, before using that snapshot."""
    from fr.acceptance.amend import frozen_fragment_edits

    before = parse_fragment(original, source=key)
    after = parse_fragment(adopted, source=key) if adopted is not None else None
    errors = frozen_fragment_edits(key, before, after, "the earlier merge")
    if errors:
        raise FoldError("; ".join(errors))
    return len(before.amendments)


def _merged_outside(root: Path, layout: Layout, only: frozenset[str] | None = None) -> _Merged:
    """What the merged features hold. *only* limits whose texts are read, never the view. Git
    is asked once for all the features, as `_fold` asks it once for all the fragments
    (gh#2024). A feature the layout pins (`CleanLayout.pins`) is read at its pin alone: an
    adopted one's additions there (its first freeze stays), one whose merge cannot be told by
    its pinned text, never by its later versions."""
    from fr.artifacts.clean_layout import CleanLayout
    from fr.artifacts.view import ViewUnreachable
    from fr.placement.merged import merged_features
    from fr.placement.refhistory import ShallowHistory, whole

    frozen: dict[str, dict[str, str]] = {}
    dropped: list[str] = []
    try:
        judged = merged_features(layout, root)
        if judged.ref is not None and not judged.index and judged.unmerged:
            unread = "; ".join(judged.notices) or f"{judged.ref} names no commit here"
            raise FoldError(f"which features merged cannot be told: {unread}")
        if layout.placement == STEALTH:  # under quiet the two are one repository
            whole(root, "what merged when on the default branch")
        view = layout.rows_merged(judged)
        notices = list(view.notices)
        found = layout.frozen_commits(view.features, KIND)
        pins = layout.pins if isinstance(layout, CleanLayout) else {}
        read = (view if only is None else _narrowed(view, only)).features
        late = [f.feature for f in read if f.rows_untold and f.feature not in pins]
        versions = layout.versions(late, KIND) if late else {}
    except ShallowHistory as e:
        raise FoldHistoryError(str(e)) from e
    except ViewUnreachable as e:
        raise FoldError(f"the commits the merged features are frozen at cannot be read: {e}") from e
    at = {  # with no merge known, its versions alone say what it held
        f.feature: (f.feature, commit, KIND)
        for f in read
        if (commit := found[f.feature][0])
        and (f.feature in pins or not (f.rows_untold and not f.rows_at))
    }
    adopted = {
        f.feature: (f.feature, pins.get(f.feature, f.adoption_commit), KIND)
        for f in read
        if f.adoption_commit
    }
    got = layout.files([*at.values(), *adopted.values()])
    original_count: dict[str, int] = {}
    for feature in read:
        why = found[feature.feature][1]
        if why:
            notices.append(why)
            dropped.append(feature.feature)
        frozen[feature.feature] = {}
        fid = feature.feature
        if fid not in at:
            if fid in adopted:
                raise FoldError(f"{fid}: cannot read the original freeze before adoption: {why}")
            continue
        texts = got[at[fid]]
        if isinstance(texts, ViewUnreachable):
            msg = f"{feature.feature}'s merged fragments cannot be read: {texts}"
            raise FoldError(msg) from texts
        if fid in adopted:
            later = got[adopted[fid]]
            if isinstance(later, ViewUnreachable):
                raise FoldError(f"{fid}'s adopted fragment cannot be read: {later}") from later
            for key, original in texts.items():
                original_count[key] = _adopted_fragment(key, original, later.get(key))
            for key in later.keys() - texts.keys():
                original_count[key] = 0
            texts = later
        frozen[fid] = texts
    return _Merged(view, frozen, versions, tuple(notices), tuple(dropped), original_count)


def merged_row_ids(
    root: Path,
    own_rows: frozenset[str],
    *,
    current: Effective | None = None,
    layout: Layout | None = None,
) -> frozenset[str]:
    """The rows R16 holds to "changes only by amendment": those merged on the default
    ref. Under `repo`, the default ref's fold defines them (none without a default ref).
    Under quiet and stealth (R17's clause), every row the fold knows that this branch's
    own fragments (*own_rows*) do not define, plus every row its own feature defined
    when it merged (its fragments frozen at the merge; PR #1437 review F2). *current*
    is the fold of *root* when the caller already has it, *layout* the one it was read in
    (default: a reader's). Every failure is an `AcceptanceError`. The one definition the
    record engine and `deliver` share."""
    if outside_repo(root) is None:
        merged = default_ref_fold(root)
        return frozenset(merged.owners) if merged is not None else frozenset()
    fold_now = current if current is not None else effective(root, layout=layout)
    found = frozenset(fold_now.owners) - own_rows
    frozen = own_merged_fragments(root, layout)
    if frozen is not None:
        found |= {r.id for rel, t in frozen[0].items() for r in parse_fragment(t, source=rel).rows}
    return found


def own_merged_fragments(
    root: Path, layout: Layout | None = None
) -> tuple[dict[str, str], dict[str, str], str] | None:
    """Under quiet and stealth, when this branch's own feature is merged: (its fragments
    frozen at the merge, its working ones, the default ref), keyed as a message names
    them. None otherwise, and a refusal when its merge cannot be told: nothing says then that
    no row of it has merged. What `check`'s in-place-edit refusal reads (R16)."""
    layout = layout if layout is not None else _quiet_root(root)
    if layout is None or layout.own is None:
        return None
    found = _merged_outside(root, layout)
    view, frozen = found.view, found.frozen
    own = [f for part in layout.own_parts if (f := view.get(part)) is not None]
    for f in own:
        if f.rows_untold:
            raise FoldError(
                f"{f.feature}: {f.rows_untold}; which of its rows have merged cannot be told, so "
                "no change of one can be checked"
            )
    if not own or view.ref is None:
        return None
    ref = view.ref.removeprefix("refs/remotes/")
    mine = {
        layout.rel(KIND, _slug(layout, name)): text
        for part in layout.own_parts
        for name, text in frozen.get(part, {}).items()
    }
    return mine, _working_fragments(layout), ref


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
    positions: Mapping[str, int] | None = None,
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
    introduced: dict[str, int] = {}
    for row, path, i, feature in pending_rows:
        define(row, path, i, feature)
        if positions:
            introduced[row.id] = positions[path]
    # Ordered as the merge of this branch will order them (one commit, a tie):
    # base, then feature slug, then list index (plan journal `fold-ties-break-by-base`).
    pending.sort(key=lambda t: (t[2].base, t[0], t[1]))
    if positions:
        # Distinct queue entries land in separate commits. Sorting by base across
        # candidates could make an out-of-order amendment look correctly based.
        pending.sort(key=lambda t: positions[t[3]])
    queue += [(a, path, False, k) for _, k, a, path in pending]

    if len(set(repos.values())) > 1:
        listed = ", ".join(f"{p} ({r})" for p, r in sorted(repos.items()))
        raise FoldError(f"fragments disagree on `repo:`: {listed}")

    state = {rid: row for rid, (row, _, _) in rows.items()}
    amenders: dict[str, frozenset[str]] = {}
    for path, frag in merged.items():
        fid = admit.defines(path) if admit is not None else None
        if fid is not None:
            for a in frag.amendments:
                amenders[a.row] = amenders.get(a.row, frozenset()) | {fid}
    revisions = dict.fromkeys(state, 0)
    contested: set[str] = set()
    retired: dict[str, Row] = {}
    stale: list[StalePending] = []
    for amendment, path, is_merged, index in queue:
        rid = amendment.row
        # A combined slot cannot lend a later candidate's definition to an earlier
        # amendment. All parts of one candidate still share one introduction position.
        future = (
            not is_merged
            and positions is not None
            and rid in introduced
            and introduced[rid] > positions[path]
        )
        if future or (rid not in state and rid not in retired):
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
                owner=admit.defines(rows[rid][1]), home=owners[rid],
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
