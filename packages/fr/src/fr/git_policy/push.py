"""`fr push`'s engine (spec 2026-11-04-repo-feature-settings R12-R14).

What fr may push is the branch's UNPUSHED first-parent commits: those not on the
remote branch (read live with `ls-remote`, never only from a tracking ref that may
be stale) and not on any remote-tracking ref, which on a first push is the range
since the merge-base with the default ref. Nothing outside that range is ever
rewritten, so the push is always a fast-forward: no force flag exists here.

Under `git.history: squash-unpushed` the range is split into segments at every
merge commit and every `chore(fr): migrate …` commit (known by its `Fr-Commit:
migrate` trailer, or by its subject when it predates the trailer). Those are replayed as they
are (`git commit-tree` with their own tree and parents, so each keeps its tree),
and each segment between them becomes one commit carrying the segment's last tree,
with a subject fr composes through the templates. The final tree never changes.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from fr._hosts import without_url_creds
from fr.git import git_env
from fr.git_policy.templates import (
    fr_commit_kind,
    parse_subject,
    render_subject,
    subject_ok,
    template_for,
)
from fr.settings.model import Settings

FORCE_FLAGS = ("-f", "--force", "--force-with-lease", "--force-if-includes", "--mirror")
"""Never passed. `_git` refuses any argv carrying one, as a last line of defence."""

_TIMEOUT = 120


class PushRefusedError(Exception):
    """`fr push` will not push; the message names what and why."""


# GitHub's own phrase; "workflow" alone also matches a branch name (review p2-r5).
_WORKFLOW_REFUSAL = re.compile(r"refusing to allow .{0,80}? to create or update workflow", re.I)


def workflow_permission_hint(stderr: str) -> str | None:
    """What to do when GitHub refused the push because the credential may not create or
    update workflow files (spec 2026-12-02-consumer-ci-pin R11), else None. GitHub says
    `refusing to allow an OAuth App … without `workflow` scope` or `… a GitHub App …
    without `workflows` permission`; Gitea and GitLab have no such rule."""
    if _WORKFLOW_REFUSAL.search(stderr) is None:
        return None
    return (
        "this branch changes a workflow file, and the credential git pushed with may not "
        "create or update workflows: push with a credential that has workflow permission, "
        "for example `gh auth refresh -s workflow`, or a token with workflows permission"
    )


def run_git(
    cwd: Path,
    args: Sequence[str],
    env: Mapping[str, str] | None = None,
    stdin: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """The one git runner `fr push` and `fr pr create` use (tests record its argv). A read-only
    question asked again in one command is answered from `git_cache.answer` while nothing it
    read has changed."""
    from fr import git_cache

    def ask() -> subprocess.CompletedProcess[str]:
        done = subprocess.run(
            ["git", *args],
            cwd=cwd,
            env=git_env({"GIT_TERMINAL_PROMPT": "0"}, env),
            input=stdin,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT,
            check=False,
        )
        done.stderr = without_url_creds(done.stderr or "")
        return done

    if stdin is not None or env:
        return ask()
    # its own key: its environment is not git_answer's, so git's messages may read otherwise
    return git_cache.answer(Path(cwd), tuple(args), ask, "push")  # type: ignore[no-any-return]


def _git(
    root: Path, *args: str, env: Mapping[str, str] | None = None, stdin: str | None = None
) -> str:
    if any(a in FORCE_FLAGS or a.startswith("--force") for a in args) or (
        args and args[0] == "push" and any(a.startswith("+") for a in args[1:])
    ):
        raise PushRefusedError(f"refusing a forced git call: git {' '.join(args)}")
    done = run_git(root, args, env, stdin)
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        raise PushRefusedError(f"`git {' '.join(args)}` failed: {detail}")
    return done.stdout


@dataclass(frozen=True)
class Commit:
    sha: str
    parents: tuple[str, ...]
    tree: str
    subject: str
    message: str
    author: dict[str, str]


def _commit(root: Path, sha: str) -> Commit:
    fmt = "%H%x00%P%x00%T%x00%an%x00%ae%x00%aI%x00%B"
    sha_, parents, tree, name, email, date, message = _git(
        root, "show", "-s", f"--format={fmt}", sha
    ).split("\x00", 6)
    message = message.rstrip("\n") + "\n"
    return Commit(
        sha=sha_,
        parents=tuple(parents.split()),
        tree=tree,
        subject=message.splitlines()[0] if message.strip() else "",
        message=message,
        author={
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_AUTHOR_DATE": date,
        },
    )


@dataclass(frozen=True)
class Range:
    """The unpushed first-parent commits, oldest first, and the remote branch's sha."""

    commits: tuple[Commit, ...]
    remote_sha: str | None


def unpushed(root: Path, remote: str, branch: str) -> Range:
    """The FIRST-PARENT commits `fr push` may check and squash (R13/R14; see the module
    doc). Not the range a content scan reads: that is `commits_the_push_adds`."""
    listed = _git(root, "ls-remote", "--heads", remote, f"refs/heads/{branch}").split()
    remote_sha = listed[0] if listed else None
    exclude = [f"--remotes={remote}"]
    if remote_sha is not None:
        if run_git(root, ["cat-file", "-e", f"{remote_sha}^{{commit}}"]).returncode != 0:
            raise PushRefusedError(
                f"{remote}/{branch} is at {remote_sha[:12]}, which this clone does not have: "
                f"run `git fetch {remote}` and try again"
            )
        if run_git(root, ["merge-base", "--is-ancestor", remote_sha, "HEAD"]).returncode != 0:
            raise PushRefusedError(
                f"{remote}/{branch} ({remote_sha[:12]}) is not an ancestor of HEAD: the branch "
                "has diverged, and fr never force-pushes. Integrate the remote branch "
                "(merge or rebase onto it) and push again"
            )
        exclude.append(remote_sha)
    shas = _git(root, "rev-list", "--first-parent", "--reverse", "HEAD", "--not", *exclude).split()
    return Range(tuple(_commit(root, s) for s in shas), remote_sha)


def commits_the_push_adds(root: Path, remote: str, branch: str, rev: str = "HEAD") -> list[str]:
    """EVERY commit `git push <remote> <rev>:<branch>` would add to the remote, oldest
    first: `rev-list <rev> --not <remote tips>`, WITHOUT `--first-parent` (lens
    l-security-r1).

    This is the range a content scan (stealth's "no fr file reaches the target", R24)
    must read: a merged side branch that adds a file and later removes it puts that file
    in the remote's history although no first-parent commit names it. `unpushed` is a
    different question (which commits R13/R14 may check and squash) and stays
    first-parent.

    The exclusion is read LIVE from the remote with `ls-remote` (the target branch and
    the remote's default `HEAD`), never from remote-tracking refs, which a stale fetch
    or a hand-made ref could point past a commit the remote does not hold. Fails closed:
    a remote it cannot read, or a remote tip this clone does not hold, refuses."""
    done = run_git(root, ["ls-remote", remote, "HEAD", f"refs/heads/{branch}"])
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        raise PushRefusedError(
            f"cannot read {remote}'s tips to decide which commits the push adds: {detail}"
        )
    tips: list[str] = []
    for line in done.stdout.splitlines():
        words = line.split()
        if len(words) == 2 and words[0] not in tips:
            tips.append(words[0])
    for sha in tips:
        if run_git(root, ["cat-file", "-e", f"{sha}^{{commit}}"]).returncode != 0:
            raise PushRefusedError(
                f"{remote} is at {sha[:12]}, which this clone does not have: run "
                f"`git fetch {remote}` and try again"
            )
    exclude = ["--not", *tips] if tips else []
    return _git(root, "rev-list", "--reverse", rev, *exclude).split()


def push_moves_remote(root: Path, remote: str, branch: str) -> bool:
    """Whether `git push <remote> HEAD:<branch>` would change the remote at all: it adds
    a commit the remote does not hold, or moves an existing remote branch to another
    commit. Read LIVE (`commits_the_push_adds`, `ls-remote`), never from remote-tracking
    refs, so a stale or hand-made ref cannot read as "nothing to push" (alacarte
    l-security-r1). A branch absent on the remote whose HEAD adds no commit moves
    nothing: creating it would carry no code (l-errors-r5). Fails closed like
    `commits_the_push_adds`: a remote it cannot read refuses."""
    if commits_the_push_adds(root, remote, branch):
        return True
    done = run_git(root, ["ls-remote", remote, f"refs/heads/{branch}"])
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        raise PushRefusedError(f"cannot read {remote}'s {branch}: {detail}")
    words = done.stdout.split()
    if not words:
        return False
    return words[0] != _git(root, "rev-parse", "HEAD").strip()


def is_migration(settings: Settings, commit: Commit) -> bool:
    """A `chore(fr): migrate …` commit: by its `Fr-Commit` trailer, which every
    template keeps (p4-r2); else, for a commit written before the trailer existed,
    by its subject, as written then or through a template naming type and scope."""
    kind = fr_commit_kind(commit.message)
    if kind is not None:
        return kind == "migrate"
    if commit.subject.startswith("chore(fr): migrate "):
        return True
    commit_t = settings.git.commit
    for template in (commit_t.without_issue, commit_t.with_issue):
        values = parse_subject(template, commit.subject)
        if (
            values is not None
            and values.get("type") == "chore"
            and values.get("scope") == "fr"
            and values.get("summary", "").startswith("migrate ")
        ):
            return True
    return False


def check_subjects(settings: Settings, commits: Sequence[Commit], issue: int | None) -> None:
    """R14: every unpushed non-merge commit's subject matches the template."""
    bad = [
        c
        for c in commits
        if not subject_ok(settings, c.subject, parents=len(c.parents), issue=issue)
    ]
    if bad:
        template = template_for(settings, issue)
        lines = "\n".join(f"  {c.sha[:12]} {c.subject}" for c in bad)
        raise PushRefusedError(
            f"{len(bad)} unpushed commit(s) do not match the commit template "
            f"{template!r} (git.commit.{'with' if issue is not None else 'without'}_issue):\n"
            f"{lines}\nReword them (e.g. `git commit --amend` on the last one, or an "
            "interactive rebase of unpushed commits) and push again"
        )


def _is_fr_own(commit: Commit, values: Mapping[str, str]) -> bool:
    """fr's own commit: its `Fr-Commit` trailer, else (older commits) a parsed
    `chore`/`fr` type and scope."""
    if fr_commit_kind(commit.message) is not None:
        return True
    return (values.get("type"), values.get("scope")) == ("chore", "fr")


def _composed(
    settings: Settings, segment: Sequence[Commit], issue: int | None, *, plain: bool = False
) -> str:
    """The subject of a squashed segment: the values of its first commit that is not
    fr's own bookkeeping (else its first commit), rendered through the templates.
    *plain* (stealth, review pr1431-r4): the subject and the folded subjects only, with
    no line crediting fr, since only the code commits reach a stealth target (R24)."""
    commit_t = settings.git.commit
    parsed: list[tuple[Commit, dict[str, str]]] = []
    for c in segment:
        for template in (
            template_for(settings, issue),
            commit_t.without_issue,
            commit_t.with_issue,
        ):
            values = parse_subject(template, c.subject)
            if values is not None:
                parsed.append((c, values))
                break
    if not parsed:  # unreachable after check_subjects; never invent values
        raise PushRefusedError("no commit in a squash segment has a subject the template reads")
    chosen = next((v for c, v in parsed if not _is_fr_own(c, v)), parsed[0][1])
    # A template need not name every placeholder (`[{scope}] {summary}` has no type).
    subject = render_subject(
        settings,
        chosen.get("type", ""),
        chosen.get("scope", ""),
        chosen.get("summary", ""),
        issue,
    )
    folded = "\n".join(f"- {c.subject}" for c in segment)
    if plain:
        return f"{subject}\n\n{folded}\n"
    return f"{subject}\n\nSquashed by fr push (git.history: squash-unpushed) from:\n{folded}\n"


_COMPOSED = "fr push: squash-unpushed"


def composed_from(root: Path, branch: str, product: str) -> bool:
    """Did our own last squash replace a line containing this local product?"""
    log = run_git(root, ["reflog", "show", "-2", "--format=%H %gs", f"refs/heads/{branch}"])
    entries = log.stdout.splitlines()
    if log.returncode or len(entries) != 2 or entries[0] != f"{_sha(root, 'HEAD')} {_COMPOSED}":
        return False
    old = entries[1].partition(" ")[0]
    return (
        not run_git(root, ["merge-base", "--is-ancestor", product, old]).returncode
        and not run_git(root, ["diff", "--quiet", old, "HEAD", "--"]).returncode
    )


def squash(
    root: Path,
    settings: Settings,
    branch: str,
    commits: Sequence[Commit],
    issue: int | None,
    *,
    plain: bool = False,
) -> str | None:
    """Rewrite the unpushed range (R13); the new head, or None when nothing changed.

    *plain* is stealth's (review pr1431-r4): the composed messages credit nothing to fr,
    and a commit whose subject names fr refuses BEFORE anything is rewritten, since its
    subject would be folded into the message that reaches the target."""
    if not commits:
        return None
    if plain:
        from fr.placement.stealth import fr_naming

        named = [c for c in commits if fr_naming(c.subject)]
        if named:
            lines = "\n".join(f"  {c.sha[:12]} {c.subject}" for c in named)
            raise PushRefusedError(
                "under placement stealth only the code commits reach the target (R24), and "
                f"{len(named)} unpushed commit subject(s) name fr:\n{lines}\nReword them, or "
                "drop the commits that hold only fr's files, and push again; nothing was "
                "rewritten"
            )
    head = commits[-1].sha
    parent = commits[0].parents[0] if commits[0].parents else None
    if parent is None:
        raise PushRefusedError("refusing to squash a branch's root commit")
    segment: list[Commit] = []

    def flush(parent: str) -> str:
        if not segment:
            return parent
        if len(segment) == 1 and segment[0].parents[0] == parent:
            # One commit, parent unchanged: nothing to rewrite. It is still flushed:
            # a segment left behind would be folded again at the next flush (p4-r1).
            return segment.pop().sha
        message = _composed(settings, segment, issue, plain=plain)
        new = _git(
            root,
            "commit-tree",
            segment[-1].tree,
            "-p",
            parent,
            "-F",
            "-",
            env=segment[0].author,
            stdin=message,
        ).strip()
        segment.clear()
        return new

    for c in commits:
        if (
            len(c.parents) > 1
            or is_migration(settings, c)
            or fr_commit_kind(c.message) == "boundary"
        ):
            parent = flush(parent)
            if c.parents[0] == parent:
                parent = c.sha
                continue
            others = [p for q in c.parents[1:] for p in ("-p", q)]
            parent = _git(
                root,
                "commit-tree",
                c.tree,
                "-p",
                parent,
                *others,
                "-F",
                "-",
                env=c.author,
                stdin=c.message,
            ).strip()
        else:
            segment.append(c)
    parent = flush(parent)
    if parent == head:
        return None
    if _git(root, "rev-parse", f"{parent}^{{tree}}").strip() != commits[-1].tree:
        raise PushRefusedError("the squash would change the final tree; nothing was rewritten")
    _git(
        root,
        "update-ref",
        "-m",
        _COMPOSED,
        f"refs/heads/{branch}",
        parent,
        head,
    )
    return parent


MAX_PUSH_ATTEMPTS = 3
"""Quiet's replay bound (R23): this many rejected pushes of `fr`, then a refusal."""

QUIET_BRANCH = "fr"


def _sha(root: Path, ref: str) -> str | None:
    done = run_git(root, ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"])
    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def fr_pending(root: Path, remote: str) -> bool:
    """Local `fr` holds commits `<remote>/fr` (as last fetched) does not."""
    local = _sha(root, f"refs/heads/{QUIET_BRANCH}")
    if local is None:
        return False
    tracking = _sha(root, f"refs/remotes/{remote}/{QUIET_BRANCH}")
    if tracking is None:
        return True
    return _git(root, "rev-list", "--count", f"{tracking}..{local}").strip() != "0"


def replay(fr_root: Path, remote: str, tip: str | None = None) -> str:
    """Fetch `<remote>/fr` and replay this checkout's unpushed fr commits, up to *tip* (default:
    the local tip; a pusher passes the one it vetted), onto it, the caller holding the
    worktree's lock. Built
    as git objects first (`fr.git_policy.vouch.rebuild`), so nothing moves when a commit does
    not apply; a commit fr made stays vouched for. Features write disjoint paths, so the replay
    is clean; a conflict means the same path, which is refused naming it. An uncommitted change
    of another session stays as it is: `vouch.move` refuses, by name, only a file it would
    overwrite. The new tip."""
    from fr.git_policy import vouch
    from fr.placement.quiet import fr_worktree_problem

    problem = fr_worktree_problem(fr_root, dirty=False)
    if problem is not None:  # p3-r8: say what is wrong, never "the same path"
        raise PushRefusedError(f"cannot replay this feature's `{QUIET_BRANCH}` commits: {problem}")
    tracking = f"refs/remotes/{remote}/{QUIET_BRANCH}"
    _git(fr_root, "fetch", "--no-tags", remote, f"+refs/heads/{QUIET_BRANCH}:{tracking}")
    tip = tip or _sha(fr_root, f"refs/heads/{QUIET_BRANCH}")
    onto = _sha(fr_root, tracking)
    if onto is None or tip is None:
        raise PushRefusedError(f"cannot replay onto {remote}/{QUIET_BRANCH}: it cannot be read")
    commits = _git(fr_root, "rev-list", "--reverse", tip, "--not", tracking).split()
    try:
        new_tip, mapping = vouch.rebuild(fr_root, onto, commits)
    except PushRefusedError as e:
        raise PushRefusedError(
            f"cannot replay this feature's `{QUIET_BRANCH}` commits onto "
            f"{remote}/{QUIET_BRANCH}: {e}; resolve it on the fr worktree and push again"
        ) from e
    vouch.move(fr_root, tip, new_tip)
    vouch.carry_made(fr_root, mapping)
    return new_tip


@dataclass
class CarryPush:
    """One migration holding the shared lock from before the carry through recovery.

    Only commits made in this attempt can be taken back. Once a push starts we must
    prove non-publication before doing so, even if the git process failed or timed out.
    """

    shared: Path
    product: str
    original_fr: str
    removing: bool = False
    carry: str | None = None
    record: str | None = None
    publication: str = "not attempted"
    paired: bool = False

    @property
    def metadata(self) -> str:
        return self.record or self.carry or self.original_fr

    def pair(self, root: Path, branch: str, *, keep: bool) -> None:
        """Both refs or neither. A retry never guesses from subjects or a tracking ref."""
        verb = "create" if keep else "delete"
        _git(
            root,
            "update-ref",
            "--stdin",
            stdin=(
                f"{verb} refs/fr/migrate-branch/{branch} {self.product}\n"
                f"{verb} refs/fr/migrate-metadata/{branch} {self.metadata}\n"
            ),
        )
        self.paired = keep

    def remote_tips(self, root: Path, remote: str, branch: str) -> tuple[str | None, str | None]:
        """Read both destinations together. A fetch mirror is not proof of a push."""
        _same_destination(root, remote)
        code_ref, fr_ref = f"refs/heads/{branch}", f"refs/heads/{QUIET_BRANCH}"
        listed = _git(root, "ls-remote", "--heads", remote, code_ref, fr_ref)
        refs = {}
        for row in listed.splitlines():
            sha, sep, ref = row.partition("\t")
            if (
                not sep
                or ref not in (code_ref, fr_ref)
                or ref in refs
                or not re.fullmatch(f"[0-9a-f]{{{len(self.product)}}}", sha)
            ):
                raise PushRefusedError("cannot read the remote tips")
            refs[ref] = sha
        return refs.get(code_ref), refs.get(fr_ref)

    def observe(
        self, root: Path, remote: str, branch: str, tip: str | None, *, rejected: bool
    ) -> None:
        code, metadata = self.remote_tips(root, remote, branch)
        if code == self.product and metadata == self.metadata:
            self.publication = "confirmed"
        elif not rejected:
            # Even a successful read of the old tips cannot exclude a receive-pack
            # still finishing after a timeout or transport disconnect.
            raise PushRefusedError("no final rejection from the destination")
        elif code != self.product and (not tip or metadata != tip):
            # A different, newer tip could include the attempted commit. A missing ref
            # or a strict ancestor cannot. Never infer absence from a stale tracking ref.
            for sent, seen in ((self.product, code), (tip, metadata)):
                if (
                    sent
                    and seen
                    and run_git(root, ["merge-base", "--is-ancestor", seen, sent]).returncode
                ):
                    raise PushRefusedError("the destination moved; inspect both remote refs")
            self.publication = "refused"
        else:
            raise PushRefusedError("only one destination matches; inspect both remote refs")


def _same_destination(root: Path, remote: str) -> None:
    fetch = _git(root, "remote", "get-url", remote).splitlines()
    push = _git(root, "remote", "get-url", "--push", "--all", remote).splitlines()
    if len(push) != 1 or push != fetch:
        raise PushRefusedError("cannot confirm publication from a different fetch URL")


def atomic_push(
    root: Path,
    fr_root: Path,
    remote: str,
    branch: str,
    *,
    code: bool,
    record: Callable[[], str | None] | None = None,
    carry: CarryPush | None = None,
    expected_fr: str | None = None,
) -> list[str]:
    """Quiet's push (R23): the feature branch and `fr` in ONE `git push --atomic` when
    code moved, `fr` alone when only bookkeeping did. When `fr` is rejected because
    another feature moved it, fetch, replay, retry, at most `MAX_PUSH_ATTEMPTS` times.
    Never forced. The refs pushed, in order (empty: nothing was pending).

    *record*, run first under the same lock, commits a record of the push on `fr` and
    returns that commit's subject (None: it committed nothing). When the push then
    fails, the record names something that never landed, so it is taken back off `fr`
    before the refusal is raised (gh#1433).

    A record derived from an exact placement snapshot sets *expected_fr*. Never
    replay that decision onto a different tip: the caller must read its inputs again.
    Held under the fr worktree's lock (p3-r8): every workspace of the repo shares it."""
    from fr.placement.quiet import fr_worktree_lock
    from fr.settings import SettingsError

    try:
        if carry is not None and carry.shared != fr_root:
            raise PushRefusedError("the placement worktree changed during migration")
        with fr_worktree_lock(fr_root) if carry is None else nullcontext():
            parent = (carry.carry or carry.original_fr) if carry else None
            if carry and _sha(fr_root, "HEAD") != parent:
                raise PushRefusedError("fr moved before recording the pushed head")
            subject = record() if record is not None else None
            if carry is not None and subject is not None:
                tip = _git(fr_root, "rev-parse", "HEAD").strip()
                if not parent or _git(fr_root, "show", "-s", "--format=%P", tip).strip() != parent:
                    raise PushRefusedError(f"fr moved while recording the pushed head: {tip}")
                carry.record = tip
            try:
                return _atomic_push(
                    root, fr_root, remote, branch, code=code, carry=carry, expected_fr=expected_fr
                )
            except BaseException as e:
                if subject is not None and carry is None:
                    _take_back(fr_root, subject, e)
                raise
    except SettingsError as e:
        raise PushRefusedError(str(e)) from e


def _take_back(fr_root: Path, subject: str, cause: BaseException) -> None:
    """Drop the record commit *subject* from local `fr` after a push that did not land.
    Under the lock no other feature commits on `fr`, and a replay keeps this feature's
    own commits on top, so the record is the tip; anything else is said, never reset."""
    tip = run_git(fr_root, ["log", "-1", "--format=%s"])
    if tip.returncode == 0 and tip.stdout.strip() == subject:
        done = run_git(fr_root, ["reset", "--quiet", "--keep", "HEAD~1"])
        if done.returncode == 0:
            return
        detail = (done.stderr or done.stdout).strip()
    else:
        detail = f"the tip of `{QUIET_BRANCH}` is no longer {subject!r}"
    raise PushRefusedError(
        f"{cause}; and the record committed for this push could not be taken back off "
        f"local `{QUIET_BRANCH}` ({detail}): drop the commit {subject!r} on the fr "
        "worktree before pushing again"
    ) from cause


def _atomic_push(
    root: Path,
    fr_root: Path,
    remote: str,
    branch: str,
    *,
    code: bool,
    carry: CarryPush | None,
    expected_fr: str | None = None,
) -> list[str]:
    from fr.git_policy import vouch

    # gh#2057: what `fr` carries is judged against origin/fr as it is now, every commit above it
    # must be one fr can vouch for (`vouch`), and the push sends the sha that was vetted, never
    # the branch by name: a hand commit that lands meanwhile stays local (t8-4).
    if _sha(root, f"refs/heads/{QUIET_BRANCH}") is not None:
        vouch.fetch(root, remote)
    for _ in range(MAX_PUSH_ATTEMPTS):
        if (
            expected_fr is not None
            and _sha(root, f"refs/remotes/{remote}/{QUIET_BRANCH}") != expected_fr
        ):
            raise PushRefusedError("the placement tip changed; recheck the record before retrying")
        pending = fr_pending(root, remote)
        tip = vouch.vet(fr_root, remote) if pending else None
        from fr.git_policy.boundaries import SENDING, protect

        sending = SENDING.get()
        if tip or sending:
            if not tip:
                raise PushRefusedError("no pending boundary; reconcile publication first")
            protect(fr_root, f"refs/remotes/{remote}/{QUIET_BRANCH}", tip, code=code)
        else:
            from fr.git_policy.boundaries import marker

            if marker(fr_root).exists():
                raise PushRefusedError("unconfirmed boundary; resume its owning run first")
        names = ([branch] if code else []) + ([QUIET_BRANCH] if tip else [])
        if expected_fr is not None:
            # fetch deliberately tolerates an absent destination for a first
            # push. A snapshot-based archive must never create that branch.
            _same_destination(root, remote)
            ref = f"refs/heads/{QUIET_BRANCH}"
            destination = _git(root, "ls-remote", "--heads", remote, ref).split()
            if destination != [expected_fr, ref]:
                raise PushRefusedError("placement branch missing or changed; retry archive")
        if not names:
            return []
        if carry:
            expected = carry.metadata
            if (
                _sha(fr_root, "HEAD") != expected
                or (tip or _sha(root, f"refs/remotes/{remote}/{QUIET_BRANCH}")) != expected
                or _git(fr_root, "symbolic-ref", "-q", "HEAD").strip() != "refs/heads/fr"
            ):
                raise PushRefusedError(f"fr moved before the atomic push; expected {expected}")
            if (
                _sha(root, "HEAD") != carry.product
                or _git(root, "symbolic-ref", "-q", "HEAD").strip() != f"refs/heads/{branch}"
            ):
                raise PushRefusedError(f"{branch} moved before the atomic push")
            if carry.paired or tip is None:
                # A fetch of a deleted branch can leave its tracking ref in place.
                # Never turn an uncertain atomic send into a product-only retry.
                observed, placed = carry.remote_tips(root, remote, branch)
                if placed is None:
                    raise PushRefusedError(f"{remote}/fr is missing; not recreating it")
                if (observed, placed) == (carry.product, expected):
                    carry.publication = "confirmed"
                    if carry.paired:
                        carry.pair(root, branch, keep=False)
                    return [branch, QUIET_BRANCH]
                if tip is None:
                    # An earlier carry can already contain this exact removal's head.
                    # Do not recreate it if deleted during the send. Check it again
                    # after sending the product: Git would skip an up-to-date ref.
                    if placed != expected:
                        raise PushRefusedError("the destination lost the carried metadata")
                elif observed == carry.product or placed == expected:
                    raise PushRefusedError("the destination does not hold the expected pair")
        bound = carry.product if carry else sending.product if sending else None
        product = f"{bound}:refs/heads/{branch}" if bound else branch
        specs = ([product] if code else []) + ([f"{tip}:refs/heads/{QUIET_BRANCH}"] if tip else [])
        argv = (
            ["push", "--atomic", "-u", remote, *specs]
            if len(specs) > 1
            else ["push", *(["-u"] if code else []), remote, *specs]
        )
        if any(a in FORCE_FLAGS or a.startswith("+") for a in argv[1:]):  # a last defence
            raise PushRefusedError(f"refusing a forced git call: git {' '.join(argv)}")
        if carry is not None:
            if not carry.paired:
                carry.pair(root, branch, keep=True)
            argv.insert(1, "--porcelain")
            carry.publication = "uncertain"
        try:
            done = run_git(root, argv)
        except (OSError, subprocess.SubprocessError) as exc:
            if carry is None:
                raise
            done = subprocess.CompletedProcess(argv, 1, "", str(exc))
        if carry is not None:
            # A ref Git reported as up to date was not part of its atomic update.
            skipped = any(line.startswith("=\t") for line in done.stdout.splitlines())
            if done.returncode == 0 and tip is not None and not skipped:
                carry.publication = "confirmed"
            else:
                try:
                    rejected = any(
                        line.startswith("!\t") and "\t[remote rejected]" in line
                        for line in done.stdout.splitlines()
                    )
                    carry.observe(root, remote, branch, tip, rejected=rejected)
                except (PushRefusedError, OSError, subprocess.SubprocessError) as exc:
                    raise PushRefusedError(f"{done.stderr.strip()}; {exc}") from exc
                if carry.publication != "confirmed":
                    raise PushRefusedError(f"push refused: {(done.stderr or done.stdout).strip()}")
        if done.returncode == 0 or carry is not None:
            if tip is not None:
                run_git(root, ["update-ref", f"refs/remotes/{remote}/{QUIET_BRANCH}", tip])
                vouch.prune(fr_root, remote)
            if carry is not None:
                carry.pair(root, branch, keep=False)
            return names
        detail = (done.stderr or done.stdout).strip()
        listed = run_git(root, ["ls-remote", "--heads", remote, f"refs/heads/{QUIET_BRANCH}"])
        words = listed.stdout.split()
        remote_fr = words[0] if words else None
        tracking = _sha(root, f"refs/remotes/{remote}/{QUIET_BRANCH}")
        # What the last fetch brought may stand beside this clone's own commits already.
        beside = tracking is not None and run_git(
            fr_root, ["merge-base", "--is-ancestor", tracking, "HEAD"]
        ).returncode == 1  # fmt: skip
        moved = remote_fr != tracking or beside
        if expected_fr is not None or tip is None or listed.returncode != 0 or not moved:
            raise PushRefusedError(f"`git {' '.join(argv)}` failed: {detail}")
        # t8-9: vet what the replay would carry against origin/fr as it is now, before anything
        # moves; a refusal leaves the local branch exactly as it was.
        vouch.fetch(fr_root, remote)
        vouch.vet(fr_root, remote, tip)
        replay(fr_root, remote, tip)
    raise PushRefusedError(
        f"{remote} rejected refs/heads/{QUIET_BRANCH} {MAX_PUSH_ATTEMPTS} times: it kept "
        "moving under other features' pushes. Nothing was forced; run `fr push` again"
    )
