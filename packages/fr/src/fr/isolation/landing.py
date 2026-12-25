"""Landing analysis of the isolation lifecycle (#1517).

Whether a branch's changes reached the default branch: the archived-path
mapping, the commit-log and patch comparison, `branch_changes_present` and
`recorded_start`. Split out of `local.py`; it never imports `fr.isolation.local`.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from fr import _hosts
from fr.artifacts.layout import archived_rel
from fr.isolation.branchrefs import _main_worktree_root
from fr.isolation.reap import MergeVerification, _merged_before
from fr.isolation.runner import Runner
from fr.isolation.types import IsolationError, load_state


def _branch_added_lines(
    run: Runner, repo_root: Path, merge_base: str, branch: str, path: str
) -> list[str]:
    """The non-blank lines the branch ADDED to `path` since `merge_base`."""
    return _branch_patch_lines(run, repo_root, merge_base, branch, path)[0]


def _branch_patch_lines(
    run: Runner, repo_root: Path, merge_base: str, branch: str, path: str
) -> tuple[list[str], list[str]]:
    """The non-blank lines the branch (added, removed) in `path` since `merge_base`.

    Parsed from the branch's own diff (`+`/`-` lines, minus the `+++`/`---`
    headers). Blank / whitespace-only lines are dropped — they carry no
    identity and would trivially "match" almost any base content, weakening
    containment.
    """
    diff = run(
        [
            "git",
            "--literal-pathspecs",
            "diff",
            "--no-renames",
            "--no-ext-diff",
            "--no-textconv",
            merge_base,
            branch,
            "--",
            path,
        ],
        cwd=repo_root,
    )
    if diff.returncode != 0:
        raise IsolationError(f"could not read branch patch for {path}")
    added: list[str] = []
    removed: list[str] = []
    for ln in diff.stdout.splitlines():
        if ln.startswith(("+++", "---")):
            continue
        if ln[:1] in ("+", "-") and ln[1:].strip():
            (added if ln[0] == "+" else removed).append(ln[1:])
    return added, removed


@dataclass
class _LogCommit:
    """One commit of `_branch_blob_was_on_base`'s log: its raw diff lines for
    the path, and the non-blank lines its patch added and removed there."""

    sha: str
    raw: list[list[str]] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


_COMMIT_MARK = "\x01"


def _parse_log(stdout: str, path: str) -> list[_LogCommit]:
    """Split `git log --format=%x01%H --raw -z -p -U0` output into commits.

    A hunk line is `+`/`-` only between an `@@` header and the next
    `diff --git`, so a removed line whose text starts `-- ` (shown as `--- …`)
    is still content, not a file header.
    """
    commits: list[_LogCommit] = []
    in_hunk = False
    fields = iter(stdout.split("\0"))
    for block in fields:
        for line in block.split("\n"):
            if line.startswith(_COMMIT_MARK):
                commits.append(_LogCommit(line[1:]))
                in_hunk = False
            elif not commits:
                continue
            elif line.startswith("diff --git "):
                in_hunk = False
            elif line.startswith("@@"):
                in_hunk = True
            elif in_hunk and line[:1] in ("+", "-"):
                if line[1:].strip():
                    (commits[-1].added if line[0] == "+" else commits[-1].removed).append(line[1:])
            elif not in_hunk and line.startswith(":"):
                # The next NUL field is a filename, never patch text. Even
                # literal pathspecs include children of a replacement directory.
                if next(fields, None) != path:
                    return []
                commits[-1].raw.append(line[1:].split())
    return commits


def _is_inverse_patch(
    commit: _LogCommit, branch_added: list[str], branch_removed: list[str]
) -> bool:
    """Does `commit`'s patch undo the branch's: it removes every non-blank line
    the branch added, and adds nothing but lines the branch removed? That is a
    revert however the surrounding lines moved in between (#739). A rewrite of
    the branch's lines adds new ones, so it is not one.

    A branch that only REMOVED lines has nothing to take away, so there the
    revert is the commit that puts every one of them back (#753 review f1);
    without that, any later removal-only commit would vacuously qualify. A
    branch with no non-blank line either way (blank-only, binary) has no patch
    to invert."""
    if not branch_added and not branch_removed:
        return False
    restores = not branch_added and not (Counter(branch_removed) - Counter(commit.added))
    return (
        (bool(branch_added) or restores)
        and not (Counter(branch_added) - Counter(commit.removed))
        and not (Counter(commit.added) - Counter(branch_removed))
    )


def _carries_patch(commit: _LogCommit, branch_added: list[str]) -> bool:
    """Does `commit`'s patch add every non-blank line the branch added? That
    is the branch landing even when the commit's blob is not the branch's: a
    squash over a CONCURRENT base edit to the same file writes a blob that
    combines both, but its own patch against its first parent is still the
    branch's (#715). A branch that added no non-blank line has no patch to
    recognise, so only its blob can land it."""
    return bool(branch_added) and not (Counter(branch_added) - Counter(commit.added))


def _branch_blob_was_on_base(
    run: Runner,
    repo_root: Path,
    merge_base: str,
    branch: str,
    base_ref: str,
    path: str,
    base_path: str | None = None,
    proof: _Proof | None = None,
) -> bool:
    """Did the branch's exact content of `path` ever appear on the base?

    True when `<branch>:<path>` resolves to the same blob as `<c>:<path>` for
    some commit `c` in `merge_base..base_ref` that touched `path`. A later merge
    that rewrote the branch's lines leaves the branch's blob in the base's own
    history; an orphan (content that never landed) matches nothing. Every
    failure — the branch lacks the file (a deletion has no blob), an
    unresolvable rev, a failed git call — reads as no match, never as a pass.

    `base_path` is where to look on the base side (default: `path` itself) — the
    `implemented/` path `fr archive` moved it to.

    ONE git call answers the whole range question (C1 perf review, #665/#598):
    `git log --raw` over `merge_base..base_ref` for `bpath` lists every
    touching commit's raw diff line in a single process, and the blob is read
    straight out of the "new blob" column — no per-commit `git rev-parse`. A
    generated report/matrix file is touched by nearly every later PR, so the
    old one-`rev-parse`-per-commit scan multiplied badly across every
    workspace in a gc sweep.

    A merge later REVERTED does not count (#716). The landing commit stays in
    history, so "the blob was written" alone would still pass; the same log,
    read oldest-first, also shows the revert — after the landing, the path is
    written back to a blob it held BEFORE the landing (at the merge-base, an
    intermediate PR's state, or a rebase merge's earlier commit). That holds
    even when later commits edit the path again, which the base's current blob
    alone would miss. Writing the branch's blob again (the revert reverted)
    re-lands it. Absence is not a "held" state: a file the branch added that
    later disappears is the consumed `.changes` fragment, and a later deletion
    counts as landed — so a revert of a branch that ONLY added files stays
    indistinguishable by content, as it always was.

    A revert applied after ANOTHER change to the path (a three-way revert)
    writes a blob the path never held, so the held-state test alone misses it
    (#739). The same call therefore also reads each commit's patch (`-p -U0`):
    a later commit that removes every non-blank line the branch added, and adds
    nothing but lines the branch removed, is the branch's patch inverted — a
    revert, whatever else moved around it (`_is_inverse_patch`). A rewrite adds
    lines of its own, so it is not one (#665 stays landed); a deletion is never
    one (absence again — the consumed fragment); and a later PR that only
    removes exactly the branch's lines reads as a revert: a safe refusal. A
    three-way re-land (a revert of such a revert) is not recognised by its
    patch, so it stays missing — the safe direction.

    The landing itself is recognised by its patch as well as its blob (#715):
    when the base edited the same file concurrently, the squash's blob combines
    both edits and is never the branch's, so a later rewrite of the branch's
    lines would hide the landing from both checks. A first-parent commit whose
    patch adds every non-blank line the branch added is that landing
    (`_carries_patch`); a line pushed to the branch after the merge is in no
    such patch, so the #320 orphan stays missing. The revert checks above then
    run from it unchanged.
    Only the base's first-parent line is read, so content that reached the
    base solely through a side branch's own commits reads as missing (safe).
    """
    bpath = base_path or path
    want = run(["git", "rev-parse", "--verify", "--quiet", f"{branch}:{path}"], cwd=repo_root)
    if want.returncode != 0 or not want.stdout.strip():
        return False
    blob = want.stdout.strip()
    held: set[str] = set()  # every blob the path held before (and at) the landing
    landed = False
    branch_patch: tuple[list[str], list[str]] | None = None  # read once, only if needed
    witnessed = False
    for commit in _path_history(run, repo_root, merge_base, base_ref, bpath):
        # `:oldmode newmode oldsha newsha status[score]` — the new blob is
        # field 3, present on every raw line (add/modify/delete/rename alike).
        for fields in commit.raw:
            if len(fields) < 4:
                continue
            old, new = fields[2], fields[3]
            if not landed and new != blob and new.strip("0"):
                if branch_patch is None:
                    branch_patch = _branch_patch_lines(run, repo_root, merge_base, branch, path)
                carries = _carries_patch(commit, branch_patch[0])
            else:
                carries = False
            matches = new == blob or carries
            if matches and not witnessed and proof is not None:
                # Earlier, unrelated equality must not stand in for a known
                # landing that discarded this path. Still track pre-landing
                # blobs for reverts, and allow re-landing after a revert.
                matches = proof.accepts(commit.sha, deletion=False)
            if matches:
                landed = witnessed = True
                seen: tuple[str, ...] = (old,)
            elif landed:
                if new in held:
                    landed = False  # reverted: the path went back to a pre-landing state
                elif new.strip("0"):
                    if branch_patch is None:
                        branch_patch = _branch_patch_lines(run, repo_root, merge_base, branch, path)
                    if _is_inverse_patch(commit, *branch_patch):
                        landed = False  # reverted three-way: the branch's patch undone
                continue
            else:
                seen = (old, new)
            # Absence (the all-zero id of an add's old side or a delete's new side,
            # 40 or 64 digits) is not a held state — see the docstring.
            held.update(b for b in seen if b.strip("0"))
    return landed


def _path_history(run: Runner, root: Path, fork: str, base: str, path: str) -> list[_LogCommit]:
    """Only changes on the base's own line, including merges against parent one.

    Keep commit identity and the patch in one call. A rename, pathspec wildcard,
    textconv or external diff must not supply evidence from a different file.
    """
    log = run(
        [
            "git",
            "-c",
            "log.follow=false",
            "--literal-pathspecs",
            "log",
            "-z",
            "--no-color",
            "--no-abbrev",
            "--raw",
            "--no-renames",
            "-p",
            "--unified=0",
            "--no-ext-diff",
            "--no-textconv",
            "--diff-merges=first-parent",
            "--first-parent",
            "--topo-order",
            "--reverse",
            "--format=%x01%H",
            f"{fork}..{base}",
            "--",
            path,
        ],
        cwd=root,
    )
    return _parse_log(log.stdout, path) if log.returncode == 0 else []


@dataclass(frozen=True)
class Landing:
    """The workspace identity, not a by-name MERGED verdict (#2123)."""

    branch: str
    default: str
    pr: dict[str, Any] | None
    created_at: str | None

    def conflicts(self, tip: str) -> bool:
        pr = self.pr or {}
        return (
            (self.created_at is not None and _merged_before(pr, self.created_at))
            or pr.get("baseRefName", self.default) != self.default
            or pr.get("headRefName", self.branch) != self.branch
            or pr.get("headRefOid", tip) != tip
            or pr.get("isCrossRepository") is True
        )


def _origin_url(run: Runner, root: Path) -> str:
    result = run(["git", "remote", "get-url", "origin"], cwd=root)
    return result.stdout.strip() if result.returncode == 0 else ""


def _origin_pr(run: Runner, root: Path, url: str) -> bool:
    """An internal PR at another namespace or service isn't a proof for origin."""
    origin = _origin_url(run, root)
    slug = _hosts.slug_from_url(origin)
    if not slug:
        return False
    if "://" not in origin:
        host, sep, path = origin.partition(":")
        if not sep or "/" in host:
            return False
        origin = f"ssh://{host}/{path}"
    try:
        remote, web = urlsplit(origin), urlsplit(url)
        if (
            not remote.hostname
            or web.hostname != remote.hostname
            or web.scheme not in ("https", "http")
        ):
            return False
        defaults = {"http": 80, "https": 443}
        if remote.scheme in defaults:
            if remote.scheme != web.scheme or (remote.port or defaults[remote.scheme]) != (
                web.port or defaults[web.scheme]
            ):
                return False
        elif remote.scheme not in ("ssh", "git"):
            return False
    except ValueError:
        return False
    return (
        re.fullmatch(rf"/{re.escape(slug)}/(?:pull|pulls|-/merge_requests)/[0-9]+", web.path)
        is not None
    )


@dataclass
class _Proof:
    """Computed once per tip, only for paths needing historical evidence."""

    run: Runner
    root: Path
    fork: str
    branch: str
    base: str
    landing: Landing

    @cached_property
    def tip(self) -> str:
        return _git_out(
            self.run,
            self.root,
            ["rev-parse", "--verify", f"{self.branch}^{{commit}}"],
            "branch tip",
            nonempty=True,
        )

    @cached_property
    def candidates(self) -> set[str] | None:
        """None: legacy blob/patch evidence only. Empty: contradictory evidence."""
        if self.landing.conflicts(self.tip):
            return set()
        pr = self.landing.pr or {}
        merge = pr.get("mergeCommit")
        oid = merge.get("oid") if isinstance(merge, dict) else None
        line = _git_out(
            self.run,
            self.root,
            ["rev-list", "--first-parent", "--parents", f"{self.fork}..{self.base}"],
            "first-parent landing history",
        ).splitlines()
        # The PR pin may name a later, unrelated commit. A direct Git
        # landing is authoritative even when that landing discarded the edit.
        pinned_parents = None
        for i, row in enumerate(line):
            sha, *parents = row.split()
            if sha == self.tip:
                # Every commit on this first-parent segment reached the base
                # by fast-forward, not just the last one.
                return {entry.split()[0] for entry in line[i:]}
            if parents[1:] == [self.tip]:
                return {sha}
            if sha == oid:
                pinned_parents = parents
        squash = pr.get("squashCommit")
        if (
            pinned_parents
            and isinstance(oid, str)
            and pr.get("state") == "MERGED"
            and pr.get("isCrossRepository") is False
            and pr.get("headRefName") == self.landing.branch
            and pr.get("headRefOid") == self.tip
            and pr.get("baseRefName") == self.landing.default
            and _origin_pr(self.run, self.root, str(pr.get("url") or ""))
            and (
                len(pinned_parents) == 1
                or (isinstance(squash, dict) and pinned_parents[1:] == [squash.get("oid")])
            )
        ):
            return {oid}
        return set() if "mergeCommit" in pr or "headRefOid" in pr else None

    def accepts(self, sha: str, *, deletion: bool) -> bool:
        if self.candidates is None:
            return not deletion  # absence alone never identifies a squash
        return sha in self.candidates


def _deletion_superseded(
    run: Runner, root: Path, fork: str, branch: str, base: str, path: str, proof: _Proof
) -> bool:
    """No post-image: prove the delete itself, then a different re-creation.

    A failed blob lookup isn't evidence of deletion. Ask for the exact old
    object and a D on both sides; a merge that discarded the change followed
    by an unrelated deletion must never pass. Restoring a pre-landing blob
    remains a revert even when another edit follows it.
    """
    raw = _git_out(
        run,
        root,
        [
            "--literal-pathspecs",
            "diff",
            "--raw",
            "-z",
            "--no-abbrev",
            "--no-renames",
            "--diff-filter=D",
            fork,
            branch,
            "--",
            path,
        ],
        "branch deletion",
    )
    meta, _, name = raw.partition("\0")
    if name != path + "\0":
        return False
    old = meta.split()[2]
    held = {old}
    deleted = False
    replaced = False
    for commit in _path_history(run, root, fork, base, path):
        if len(commit.raw) != 1 or len(commit.raw[0]) != 5:
            return False
        before, after, status = commit.raw[0][2:5]
        if deleted:
            if after in held:
                return False
            replaced = bool(after.strip("0"))
        elif status == "D" and before == old and proof.accepts(commit.sha, deletion=True):
            deleted = True
        elif after.strip("0"):
            held.add(after)
    return replaced


def _landed_at(
    run: Runner,
    repo_root: Path,
    merge_base: str,
    branch: str,
    base_ref: str,
    path: str,
    base_path: str,
    proof: _Proof | None = None,
) -> Literal["present", "superseded", "missing"]:
    """The branch's contribution to `path` (per-line containment, then blob
    equality) against `base_ref:base_path`."""
    added = _branch_added_lines(run, repo_root, merge_base, branch, path)
    if added:
        try:
            show = run(["git", "cat-file", "blob", f"{base_ref}:{base_path}"], cwd=repo_root)
        except UnicodeDecodeError:
            # A missing blob's diagnostic can contain raw filename bytes.
            # No textual evidence; still check the first-parent object ids.
            show = None
        if show is not None and show.returncode == 0:
            base_lines = set(show.stdout.splitlines())
            if all(line in base_lines for line in added):
                return "present"
    if _branch_blob_was_on_base(
        run, repo_root, merge_base, branch, base_ref, path, base_path, proof
    ):
        return "superseded"
    return "missing"


def _branch_change_present_in_file(
    run: Runner,
    repo_root: Path,
    merge_base: str,
    branch: str,
    base_ref: str,
    path: str,
    proof: _Proof | None,
) -> Literal["present", "superseded", "missing"]:
    """Is the branch's contribution to `path` reflected on `base_ref`?

    Per-line containment (#387): every non-blank line the branch added to `path`
    must appear verbatim in `base_ref:path`. This is robust to a CONCURRENT
    merge that later touches the same file elsewhere — such an edit shifts line
    numbers and diverges whole-file content, but leaves the branch's own added
    lines intact, so whole-file equality false-negatives while containment does
    not.

    When containment fails (including a file with no added line, or one absent
    from `base_ref`), fall back to blob equality (`_branch_blob_was_on_base`): a
    LATER merge that rewrote the branch's lines does not un-land them if the
    branch's exact file content was on the base after the merge.

    An fr artifact that `fr archive` later moved to `implemented/` is judged the
    same way at its archived path (`archived_rel`): the branch's added lines
    contained in `<base_ref>:<implemented path>`, or the branch's blob on that
    path in the base's history. Same soundness as the same-path check, and no
    looser than it: a missing archived file, or unrelated content, stays missing.
    Containment (not only exact blob equality) because the archive commit can carry
    the closeout's appended lines (usage capture, cursor advance) on top of the
    branch's content.

    A re-created deletion needs its own positive landing proof (#2123).
    """
    result = _landed_at(run, repo_root, merge_base, branch, base_ref, path, path, proof)
    if result != "missing":
        return result
    if proof and _deletion_superseded(run, repo_root, merge_base, branch, base_ref, path, proof):
        return "superseded"
    archived = archived_rel(path)
    if archived is None:
        return "missing"
    return _landed_at(run, repo_root, merge_base, branch, base_ref, path, archived, proof)


def _diff_names(run: Runner, repo_root: Path, args: list[str]) -> list[str]:
    """`git diff --name-only -z <args>` as real paths, raising on failure.

    A failed diff has empty stdout, which `branch_changes_present` would read
    as "nothing changed" / "nothing differs" — i.e. ALL CHANGES PRESENT (#705).
    `-z` because the default output C-quotes non-ASCII and special paths, and a
    quoted name, fed back as a pathspec, matches nothing — so an unmerged file
    also read as present (#717)."""
    res = run(["git", "diff", "--name-only", "-z", "--no-renames", *args], cwd=repo_root)
    if res.returncode != 0:
        raise IsolationError(
            f"git diff --name-only {' '.join(args[:2])} failed "
            f"(exit {res.returncode}): {(res.stderr or '').strip()}"
        )
    return [p for p in res.stdout.split("\0") if p]


def _fork_point(
    run: Runner,
    repo_root: Path,
    merge_base: str,
    branch: str,
    base_ref: str,
    start: str | None = None,
) -> str:
    """Where the branch's own changes start, for `merge_base..branch`.

    `git merge-base` answers that directly — except when the branch is an
    ANCESTOR of the base, which is what a --no-ff merge-commit landing leaves
    behind (#741): the merge-base is then the branch tip itself, the branch's
    diff is empty, and every change reads as present before a single path is
    judged, so a `git revert -m 1` of the landing still reads landed.

    For an ancestor branch the fork point is the merge-base of the branch with
    the landing merge's FIRST parent — the base as it was just before the
    landing. The landing merge is the oldest commit on the base's first-parent
    line that descends from the tip. A fast-forward (or a branch with no commits
    of its own) puts the tip itself on that line, so the landing's first parent
    IS the tip and the answer stays the tip: nothing changes for those.

    A branch landed MORE than once (merged, then extended and merged again)
    repeats the step from each fork it finds, against the base as it was before
    that landing, until a landing's first parent already holds the fork: the
    answer is where the branch left the base before its FIRST landing, so a file
    only the earlier, since-reverted landing touched is still judged (#753
    review f2). `upper` moves to a strict ancestor every step, so it ends.

    A fast-forward landing leaves no merge to mark where the branch began, so
    content alone cannot tell it from an empty branch, and a later revert of it
    would still read landed (#757). `start` is that missing evidence: the
    commit fr cut the branch from at `up` (`IsolationState.base_sha`). When the
    walk ends at the tip and `start` is a strict ancestor of it, `start` is the
    fork. A `start` that is not an ancestor (a branch name reused after a
    reset) is no evidence about this branch and is ignored.

    A branch that merged its base after `start` got those base commits by
    merge, and they are not its own changes (#1711): diffed from `start`, a
    line the base later rewrote (a release's version bump) reads as missing.
    So from `start` the fork moves past each merge of the base on the branch's
    first-parent line, oldest first, to the newest base commit merged in
    (`_past_base_merges`). A merged parent is the base only when it lies on the
    base's own first-parent line AND shares no history with the branch beyond
    the fork reached so far; a merged side topic, or a base commit holding an
    earlier landing of this branch, carries the branch's own work and never
    moves the fork (spec 2026-11-29-closeout-across-release R1, R2).

    A failed git call raises rather than returning `merge_base`, which here
    would read as ALL CHANGES PRESENT (the #705 shape).
    """
    tip = run(["git", "rev-parse", "--verify", "--quiet", f"{branch}^{{commit}}"], cwd=repo_root)
    if tip.returncode != 0 or tip.stdout.strip() != merge_base:
        return merge_base
    fork = _landing_fork(run, repo_root, merge_base, branch, base_ref)
    if fork != merge_base or not start or start == merge_base:
        return fork
    ancestor = run(["git", "merge-base", "--is-ancestor", start, merge_base], cwd=repo_root)
    if ancestor.returncode == 0:
        return _past_base_merges(run, repo_root, start, branch, base_ref)
    if ancestor.returncode == 1:
        return fork
    raise IsolationError(
        f"git merge-base --is-ancestor {start[:12]} {merge_base[:12]} failed "
        f"(exit {ancestor.returncode}): {(ancestor.stderr or '').strip()}"
    )


def _git_out(
    run: Runner, repo_root: Path, args: list[str], what: str, *, nonempty: bool = False
) -> str:
    """`git <args>`'s stripped stdout, raising `IsolationError` naming `what`
    when it fails (or, with `nonempty`, prints nothing): the fork walks' one
    failure shape, because a swallowed failure here reads as ALL CHANGES
    PRESENT (#705)."""
    res = run(["git", *args], cwd=repo_root)
    out = (res.stdout or "").strip()
    if res.returncode != 0:
        raise IsolationError(f"{what} failed (exit {res.returncode}): {(res.stderr or '').strip()}")
    if nonempty and not out:  # l-errors-r5: exit 0 and no output is no commit, not a failure
        raise IsolationError(f"{what} printed no commit")
    return out


def _past_base_merges(run: Runner, repo_root: Path, start: str, branch: str, base_ref: str) -> str:
    """The newest base commit the branch merged in after `start`, else `start`
    (`_fork_point`'s `start` case; spec 2026-11-29-closeout-across-release R1, R2).

    Each merge `M` on the branch's first-parent line in `start..branch`, oldest
    first: a non-first parent `p` moves the fork to `p` when `p` is on the
    base's first-parent line after `start` and every `merge-base --all p M^1`
    is the fork or an ancestor of it. Under `_fork_point`'s precondition every parent is an
    ancestor of the base, so ancestry alone cannot tell the base from a merged
    side topic (not on the base's line) or from a base commit that holds an
    earlier landing of this branch (its merge-base with `M^1` is newer than the
    fork); both carry the branch's own work. Every failed git call raises (the
    #705 shape: a wrong fork here reads as ALL CHANGES PRESENT)."""
    merges = _git_out(
        run,
        repo_root,
        ["rev-list", "--first-parent", "--merges", "--parents", "--reverse", f"{start}..{branch}"],
        f"git rev-list --merges {start[:12]}..{branch}",
    )
    lines = [line.split() for line in merges.splitlines() if line.strip()]
    if not lines:
        return start
    base_line = set(
        _git_out(
            run,
            repo_root,
            ["rev-list", "--first-parent", f"{start}..{base_ref}"],
            f"git rev-list --first-parent {start[:12]}..{base_ref}",
        ).split()
    )
    fork = start
    for merge, first, *others in lines:
        for parent in others:
            if parent not in base_line:
                continue  # a side topic: it reached the base only through this branch
            # EVERY best common ancestor (`--all`): on a criss-cross, plain
            # `merge-base` prints one of several, chosen by commit date, and the
            # one it skips may hold an earlier landing of this branch (p1-r1).
            commons = _git_out(
                run,
                repo_root,
                ["merge-base", "--all", parent, first],
                f"git merge-base --all {parent[:12]} {merge[:12]}^1",
                nonempty=True,
            ).split()
            if all(_at_or_below(run, repo_root, common, fork) for common in commons):
                fork = parent
    return fork


def _at_or_below(run: Runner, repo_root: Path, commit: str, fork: str) -> bool:
    """`commit` is `fork` or an ancestor of it; any git failure but "no" raises."""
    if commit == fork:
        return True
    older = run(["git", "merge-base", "--is-ancestor", commit, fork], cwd=repo_root)
    if older.returncode == 0:
        return True
    if older.returncode == 1:
        return False  # newer than the fork: it holds an earlier landing of this branch
    raise IsolationError(
        f"git merge-base --is-ancestor {commit[:12]} {fork[:12]} failed "
        f"(exit {older.returncode}): {(older.stderr or '').strip()}"
    )


def _landing_fork(run: Runner, repo_root: Path, merge_base: str, branch: str, base_ref: str) -> str:
    """`_fork_point`'s walk for an ancestor branch: back through each landing
    merge to where the branch left the base before its first landing."""
    fork, upper = merge_base, base_ref
    while True:
        line = _git_out(
            run,
            repo_root,
            ["rev-list", "--first-parent", "--ancestry-path", "--reverse", f"{fork}..{upper}"],
            f"git rev-list {fork[:12]}..{upper}",
        )
        landing = next(iter(line.split()), None)
        if landing is None:  # nothing on the base's line descends from `fork`
            return fork
        earlier = _git_out(
            run,
            repo_root,
            ["merge-base", f"{landing}^1", branch],
            f"git merge-base {landing[:12]}^1 {branch}",
            nonempty=True,
        )
        if earlier == fork:  # fast-forward: the line already held the fork
            return fork
        fork, upper = earlier, f"{landing}^1"


def _undone_earlier_landing(
    run: Runner,
    repo_root: Path,
    branch: str,
    base_ref: str,
    fork: str,
    start: str | None,
    made_on: str,
) -> list[str]:
    """The paths where the base reverted what `branch` landed before `fork` (#1818).

    The landing walk ends where the branch left the base before the landings it can see.
    When the branch landed, took the base in again (or simply went on) and landed once
    more by a direct merge or a squash, that commit already holds the first landing, so
    `fork..branch` does not show its changes and nobody judged their revert.

    The graph cannot tell that shape from a branch that was fast-forwarded or rebased onto
    a newer base before its first commit; `made_on`'s reflog can: a commit made on the
    branch, after `start` and already in `fork`, had landed.

    Only positive evidence counts: a later commit on the base's line whose patch takes a
    landed change back (`_reverted`), while the tip still holds that change. A change that
    is merely not recognisable any more (a conflict resolved in a merge, a line a release
    rewrote) is not undone. So this only ever adds a missing path, and no recorded `start`,
    one this repo no longer has, or no reflog adds nothing."""
    if not start:
        return []
    older = run(["git", "merge-base", "--is-ancestor", start, fork], cwd=repo_root)
    if older.returncode != 0:
        return []
    held = _rev_list(run, repo_root, ["--no-merges", f"{start}..{fork}"])
    made = {sha for sha, _at in _made_on_branch(run, repo_root, made_on)}
    own = [sha for sha in reversed(held) if sha in made]
    if not own:
        return []
    differing = set(_diff_names(run, repo_root, [branch, base_ref]))
    undone: dict[str, None] = {}
    for before, after, landing in _landed_changes(run, repo_root, own, start, base_ref):
        for path in _diff_names(run, repo_root, [before, after]):
            if path not in differing or path in undone:
                continue
            try:
                if _reverted(run, repo_root, before, after, landing, branch, base_ref, path):
                    undone[path] = None
            except UnicodeDecodeError:
                continue  # not text: no lines to compare, so no evidence
    return list(undone)


def _rev_list(run: Runner, repo_root: Path, args: list[str]) -> list[str]:
    return _git_out(run, repo_root, ["rev-list", *args], f"git rev-list {' '.join(args)}").split()


def _landed_changes(
    run: Runner, repo_root: Path, own: list[str], start: str, base_ref: str
) -> list[tuple[str, str, str]]:
    """(before, after, landing) for each change a revert may take back whole: every commit
    of `own` (oldest first) by itself, and each landing's net change as the base saw it.

    A landing is the first commit of the base's line that holds the commit: a merge, whose
    first-parent diff leaves out what the base did meanwhile, or, after a fast-forward,
    the commit itself, where commits next to each other on the line are one landing."""
    line = _rev_list(run, repo_root, ["--first-parent", "--reverse", f"{start}..{base_ref}"])
    at = {sha: i for i, sha in enumerate(line)}
    changes: list[tuple[str, str, str]] = []
    pending = list(own)
    while pending:
        first = pending[0]
        if first in at:
            last = first
            while at[last] + 1 < len(line) and line[at[last] + 1] in pending:
                last = line[at[last] + 1]
            landing, landed = last, set(line[at[first] : at[last] + 1])
        else:
            # Without `--first-parent`, which would drop a merge that reaches the commit
            # through its second parent only. The base's tip holds it, so one is found.
            above = set(_rev_list(run, repo_root, ["--ancestry-path", f"{first}..{base_ref}"]))
            landing = next(sha for sha in line if sha in above)
            first = landing
            landed = {
                pending[0],
                *_rev_list(run, repo_root, ["--no-merges", f"{landing}^1..{landing}"]),
            }
        changes.append((f"{first}^1", landing, landing))
        changes += [(f"{sha}^", sha, landing) for sha in pending if sha in landed]
        pending = [sha for sha in pending if sha not in landed]
    return changes


def _reverted(
    run: Runner,
    root: Path,
    before: str,
    after: str,
    landing: str,
    branch: str,
    base_ref: str,
    path: str,
) -> bool:
    """Did the base take the change `before..after` of `path` back after `landing`, and does
    `branch` still hold it? A deletion of the file is no revert (`_branch_blob_was_on_base`:
    the consumed `.changes` fragment), and putting the change back undoes the revert."""
    added, removed = _branch_patch_lines(run, root, before, after, path)
    if not added and not removed:
        return False
    show = run(["git", "show", f"{branch}:{path}"], cwd=root)
    tip = set(show.stdout.splitlines()) if show.returncode == 0 else set()
    if (set(added) - tip) if added else (set(removed) & tip):
        return False  # the branch itself moved on from it, or took the base's revert in
    reverted = False
    for commit in _path_history(run, root, landing, base_ref, path):
        if any(len(raw) > 3 and not raw[3].strip("0") for raw in commit.raw):
            continue
        if _is_inverse_patch(commit, added, removed):
            reverted = True
        elif not (Counter(added) - Counter(commit.added)) and not (
            Counter(removed) - Counter(commit.removed)
        ):
            reverted = False
    return reverted


def _branch_fork_and_changes(
    run: Runner, repo_root: Path, branch: str, base_ref: str, start: str | None = None
) -> tuple[str, list[str]]:
    """(fork point, changed names) — the one merge-base/fork computation path
    shared by `branch_changed_paths` and `branch_changes_present`, so the two
    can never drift (#696/#727/#716 all hardened this diff)."""
    mb = run(["git", "merge-base", base_ref, branch], cwd=repo_root)
    if mb.returncode != 0:
        raise IsolationError(
            f"no merge-base for {base_ref} and {branch} — unrelated histories? "
            f"If {base_ref!r} is the wrong base, pass --default-branch <branch>."
        )
    merge_base = _fork_point(run, repo_root, mb.stdout.strip(), branch, base_ref, start)
    changed = _diff_names(run, repo_root, [merge_base, branch])
    return merge_base, changed


def branch_changed_paths(
    run: Runner, repo_root: Path, branch: str, base_ref: str, start: str | None = None
) -> list[str]:
    """The paths `branch` added, modified or deleted since its fork from
    `base_ref` — the same `changed` list `branch_changes_present` diffs
    (§A, 2026-09-28-closeout-always spec). The first half of that function,
    lifted out for close-out's "what did the branch touch"."""
    return _branch_fork_and_changes(run, repo_root, branch, base_ref, start)[1]


def branch_changes_present(
    run: Runner,
    repo_root: Path,
    branch: str,
    base_ref: str,
    start: str | None = None,
    *,
    landing: Landing | None = None,
    made_on: str | None = None,
) -> MergeVerification:
    """Are the branch's changes present on `base_ref` (e.g. origin/main)?

    Compare content across squash, merge-commit and rebase landings. Verification
    and teardown also supply `landing` to prove superseded deletions, for which
    no branch blob exists. Two-stage:

    1. Fast path — a file whose `base_ref` content is byte-identical to the
       branch's is present, full stop (covers the clean squash/rebase/merge
       cases with no further work).
    2. For each file that DIFFERS on `base_ref`, fall back to per-line
       containment (`_branch_change_present_in_file`): the branch's own added
       lines must all be on `base_ref`. This is what distinguishes a genuinely
       un-merged change (the #320 orphan — a commit pushed to the branch after
       the merge shows up as a path whose added lines are absent → missing) from
       a CONCURRENT merge that later edits the same file elsewhere (#387 — the
       branch's added lines are still there, so it is NOT missing even though
       whole-file content diverged). If containment fails, the branch's exact
       blob having appeared on the base after the merge also counts as landed
       (a later merge rewrote those lines).

    `start` is the commit the branch was cut from, when fr recorded one
    (`IsolationState.base_sha`) — the only evidence of where a fast-forwarded
    branch began (`_fork_point`, #757). `made_on` is the local branch whose reflog says
    what was made on it (default: `landing`'s branch, else `branch`), which finds work
    that landed before the fork and was undone since (`_undone_earlier_landing`, #1818).

    Conservative: anything it cannot positively confirm reads as missing (a safe
    "STOP and check", never a false "verified").
    """
    merge_base, changed = _branch_fork_and_changes(run, repo_root, branch, base_ref, start)
    result = _changes_since_fork(run, repo_root, branch, base_ref, merge_base, changed, landing)
    log_of = made_on or (landing.branch if landing else branch)
    undone = _undone_earlier_landing(run, repo_root, branch, base_ref, merge_base, start, log_of)
    if not undone:
        return result
    return MergeVerification(
        list(dict.fromkeys(result.changed + undone)),
        list(dict.fromkeys(result.missing + undone)),
        False,
        [p for p in result.superseded if p not in undone],
    )


def _changes_since_fork(
    run: Runner,
    repo_root: Path,
    branch: str,
    base_ref: str,
    merge_base: str,
    changed: list[str],
    landing: Landing | None,
) -> MergeVerification:
    """`branch_changes_present` for `merge_base..branch`, whose paths are `changed`."""
    proof = _Proof(run, repo_root, merge_base, branch, base_ref, landing) if landing else None
    if not changed:
        # A post-squash commit can restore the fork tree. Relative to the
        # merged PR head it is real work, even though its net diff is empty.
        head = (landing.pr or {}).get("headRefOid") if landing else None
        if proof and isinstance(head, str) and re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", head):
            if proof.tip != head and _at_or_below(run, repo_root, head, proof.tip):
                missing = _diff_names(run, repo_root, [head, proof.tip])
                return MergeVerification(missing, missing, not missing)
        return MergeVerification(changed=[], missing=[], changes_present=True)
    differing = _diff_names(
        run, repo_root, [branch, base_ref, "--", *(f":(literal){p}" for p in changed)]
    )
    missing = []
    superseded = []
    for path in differing:
        result = _branch_change_present_in_file(
            run, repo_root, merge_base, branch, base_ref, path, proof
        )
        if result == "missing":
            missing.append(path)
        elif result == "superseded":
            superseded.append(path)
    return MergeVerification(changed, missing, not missing, superseded)


_OWN_COMMIT = re.compile(
    r"(?:commit|cherry-pick(?!: fast-forward)|revert|am)\b|(?:merge|pull)\b.*: Merge made by\b",
    re.DOTALL,
)
"""The reflog actions that put a commit made on the branch at its tip."""

_REFLOG_ENTRY = re.compile(r"([0-9a-f]{40,64}) \S*@\{(\d+)\} (.*)")

_REBASED_ONTO = re.compile(r".*\(finish\): \S+ onto ([0-9a-f]{40,64})$")


def _made_on_branch(run: Runner, repo_root: Path, branch: str) -> list[tuple[str, int]]:
    """(commit, unix time) of each tip `branch`'s reflog says was made on it, newest first;
    empty without a reflog."""
    log = run(
        [
            "git",
            "reflog",
            "show",
            "--no-color",
            "--date=unix",
            "--format=%H %gd %gs",
            f"refs/heads/{branch}",
            "--",
        ],
        cwd=repo_root,
    )
    made: list[tuple[str, int]] = []
    for line in log.stdout.splitlines() if log.returncode == 0 else []:
        entry = _REFLOG_ENTRY.match(line)
        if entry is None:
            continue
        sha, at, action = entry.groups()
        rebased = _REBASED_ONTO.match(action)
        if _OWN_COMMIT.match(action) or (rebased is not None and rebased.group(1) != sha):
            made.append((sha, int(at)))
    return made


def tip_made_on_branch(run: Runner, repo_root: Path, branch: str, *, since: str) -> bool:
    """Was `branch`'s tip commit made on the branch at or after `since`, rather than
    reached by moving it?

    A branch with no commits that was fast-forwarded to the base and a branch the base was
    fast-forwarded to end at the same commit, so the graph and `start` cannot tell them
    apart (gh#2018). The branch's reflog can: `commit: ...` against `merge origin/main:
    Fast-forward`. A finished rebase counts when it replayed something, i.e. did not stop at
    the commit it rebased onto. No reflog (disabled, expired, a branch fetched from another
    host), a failed git call or an unreadable `since` is no evidence, and answers False.

    `since` is when the workspace was created. The branch and its reflog outlive a
    workspace, so an older commit is an earlier workspace's work (gh#2022). A reflog holds
    whole seconds, so `since` is cut to its second.

    Limit: a commit of the base rewritten here (amended, reworded, cherry-picked, squashed)
    is a commit made on the branch. Its content is on the base, so a reap loses nothing."""
    try:
        created = datetime.fromisoformat(since)
    except ValueError:
        return False
    if created.tzinfo is None:
        return False
    tip = run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=repo_root)
    sha = tip.stdout.strip()
    if tip.returncode != 0 or not sha:
        return False
    floor = int(created.timestamp())
    return any(made == sha and at >= floor for made, at in _made_on_branch(run, repo_root, branch))


def recorded_start(repo_root: Path, branch: str) -> str | None:
    """The commit fr cut `branch` from at `up` (`IsolationState.base_sha`), or
    None: no record (gc reaped it, or `up` did not create the branch) or an
    unreadable one. `branch_changes_present`'s `start` for callers that hold a
    branch name rather than a state — absence only drops the #757 evidence."""
    try:
        state = load_state(_main_worktree_root(repo_root), branch)
    except Exception:
        return None
    return state.base_sha if state else None
