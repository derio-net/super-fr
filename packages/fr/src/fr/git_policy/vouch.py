"""What a push of quiet's `fr` branch may carry (gh#2057).

Every session on a host shares one `fr` worktree, and a push of `fr` carries every commit there
that `origin/fr` lacks, whoever made it. fr's own committers guard what they commit
(`fr.artifacts.commit.commit_paths`: one feature's path, never what a merged feature froze), but a
commit made by hand in that worktree passes no guard, and the branch has no review: the push is
the only gate. So before it pushes, `vet` fetches `origin/fr` and vouches for each commit above it:

- a commit fr made (its `Fr-Commit` trailer, `fr.git_policy.templates`) passed those guards when
  it was made;
- a commit fr did not make must not be a merge, and must change the files of exactly one feature
  and nothing a merged feature froze (`fr.placement.frozen.refuse`): what a run's agent commits by
  hand on its own feature (a step record, a spec) is routine.

Anything else refuses the push before a byte leaves, naming each commit. Nothing is rebased,
reset or dropped here: those commits are someone's work, and only their author may move them.
A session's own commits are never refused for being unpushed: they publish with the next push.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fr.git_policy.push import QUIET_BRANCH, PushRefusedError, run_git
from fr.git_policy.templates import fr_commit_kind


@dataclass(frozen=True)
class Unvouched:
    """A commit above `origin/fr` that fr will not publish, and why."""

    sha: str
    subject: str
    why: str


def fetch(root: Path, remote: str) -> None:
    """Bring `<remote>/fr` up to the remote's branch, so the push is vetted against what it is
    now. A remote with no `fr` yet is no failure: the push creates it."""
    tracking = f"+refs/heads/{QUIET_BRANCH}:refs/remotes/{remote}/{QUIET_BRANCH}"
    done = run_git(root, ["fetch", "--quiet", "--no-tags", remote, tracking])
    if done.returncode == 0:
        return
    listed = run_git(root, ["ls-remote", "--heads", remote, f"refs/heads/{QUIET_BRANCH}"])
    if listed.returncode == 0 and not listed.stdout.strip():
        return
    detail = (done.stderr or done.stdout).strip()
    raise PushRefusedError(
        f"cannot fetch {remote}/{QUIET_BRANCH} to see what the push would carry ({detail}); "
        "nothing was pushed"
    )


def vet(product: Path, fr_root: Path, remote: str) -> None:
    """Refuse (`PushRefusedError`, nothing pushed) when the local `fr` holds a commit above
    `<remote>/fr` that fr cannot vouch for. The caller fetched first (`fetch`)."""
    found = unvouched(product, fr_root, remote)
    if found:
        raise PushRefusedError(refusal(fr_root, found))


def unvouched(product: Path, fr_root: Path, remote: str) -> list[Unvouched]:
    """The commits above `<remote>/fr`, oldest first, that fr cannot vouch for."""
    tracking = f"refs/remotes/{remote}/{QUIET_BRANCH}"
    have = run_git(fr_root, ["rev-parse", "--verify", "--quiet", f"{tracking}^{{commit}}"])
    base = [tracking] if have.returncode == 0 else [f"--remotes={remote}"]
    listed = _ok(fr_root, ["rev-list", "--reverse", f"refs/heads/{QUIET_BRANCH}", "--not", *base])
    out: list[Unvouched] = []
    layout = None
    for sha in listed.split():
        message = _ok(fr_root, ["show", "-s", "--format=%B", sha])
        if fr_commit_kind(message) is not None:
            continue
        subject = message.partition("\n")[0].strip()
        parents = _ok(fr_root, ["rev-list", "--parents", "-n", "1", sha]).split()[1:]
        if len(parents) > 1:
            out.append(Unvouched(sha, subject, "a merge commit fr did not make"))
            continue
        if layout is None:
            from fr.artifacts.layout import layout_for

            layout = layout_for(product, read_only=True)
        why = _why(product, fr_root, layout, sha)
        if why is not None:
            out.append(Unvouched(sha, subject, why))
    return out


def _why(product: Path, fr_root: Path, layout: object, sha: str) -> str | None:
    """Why fr will not publish the commit *sha* it did not make, or None."""
    from fr.artifacts.clean_layout import CleanLayout
    from fr.placement.frozen import MergedFeatureError, refuse

    names = _ok(
        fr_root, ["diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "--no-renames",
                  "-z", sha],
    ).split("\0")  # fmt: skip
    # Names below the placement root, as the commit has them: the reader layout may stand over
    # a converted copy of the worktree, whose top is not `fr_root` (review d-r2).
    files = [Path(n) for n in names if n]
    if not isinstance(layout, CleanLayout):
        return "fr cannot tell which feature it changes"  # never published unjudged
    homes = {layout.home_of(f) for f in files}
    features = {h.feature for h in homes if h is not None}
    if None in homes or not features or features == {"repo"}:
        return "it changes files of no feature"
    if len(features) > 1:
        return f"it changes files of {len(features)} features ({', '.join(sorted(features))})"
    try:
        refuse(product, files)
    except MergedFeatureError as e:
        return f"it changes what a merged feature merged ({str(e).partition(':')[0]})"
    return None


def refusal(fr_root: Path, found: list[Unvouched]) -> str:
    """The refusal naming every commit fr will not publish, and what to do with each."""
    listed = "; ".join(f"{u.sha[:12]} {u.subject!r} ({u.why})" for u in found)
    return (
        f"the `{QUIET_BRANCH}` worktree {fr_root} holds {len(found)} commit(s) above "
        f"origin/{QUIET_BRANCH} that fr did not make and will not publish: {listed}; nothing "
        "was pushed, and no commit of anyone else's was moved. Whoever made each commit "
        "publishes it the way fr writes (one feature's "
        "files; after a merge, only below that feature's after-merge/), or drops it from the "
        f"local `{QUIET_BRANCH}` branch while no fr write runs; fr never rebases, resets or "
        "drops it"
    )


def _ok(cwd: Path, args: list[str]) -> str:
    done = run_git(cwd, args)
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        raise PushRefusedError(f"cannot read what the push would carry: git {args[0]}: {detail}")
    return done.stdout
