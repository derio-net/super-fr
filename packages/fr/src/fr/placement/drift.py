"""Placement drift, and `fr placement migrate-branch` (spec 2026-11-04-repo-feature-settings
R28; plan 2026-11-12-placement-resolver phase 7).

A feature branch whose artifacts do not match the repo's current placement must migrate
before it can merge. Two shapes of drift:

- **The workspace's** (`marker_drift`): its `.fr-isolation` marker recorded one
  placement at `up` and the quiet switch now names another, which is what a
  `fr placement move` leaves every live workspace with. Read from the filesystem alone
  (the marker, then the switch ref), so the CLI-entry gate can ask it before every
  command: a repo with no marker or no switch spawns no process, and nothing here ever
  reaches the network.
- **The branch's** (`branch_drift`): under quiet or stealth the branch's own tree
  carries fr artifacts (a placement-bound path it changed since it left the default
  ref), which must never reach a product branch (R23, R24). It needs git, so only the
  callers that are not every command ask it: `fr push`, `deliver` and `fr validate
  artifacts`, which is how CI, where there is no marker, sees it.

Detection never migrates, in any context, CI included: every caller refuses, naming
`fr placement migrate-branch`, which runs only in a valid workspace and moves the
artifacts as its own commit on each side. Under stealth there is no "each side": fr never
commits on, or pushes, the target's branch (review pr1431-r1), so the refusal names the
rewrite, and migrate-branch only copies the files into the tracking repo.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from fr.artifacts import paths
from fr.git import GitUnavailableError
from fr.git_policy.push import CarryPush, PushRefusedError
from fr.placement import move_back, move_check
from fr.placement.move_branch import into as into_clean
from fr.placement.move_git import _files, _sha, _tree, inside, refuse_foreign
from fr.placement.move_git import _git as _bytes
from fr.placement.move_write import Place
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.change import model as change_model
    from fr.git_policy.writer import Prompt, RemoteWriteGate
    from fr.placement.move_git import File
    from fr.placement.stealth import StealthRef

COMMAND: Final = "fr placement migrate-branch"


class DriftError(SettingsError):
    """A command refused because the branch's artifacts are not where the placement says."""


@dataclass(frozen=True)
class Drift:
    recorded: str
    """The placement the branch's artifacts follow."""
    current: str
    """The repo's placement now."""
    files: tuple[str, ...] = ()
    """For a branch's drift: the fr artifacts its own tree carries."""


def _current(root: Path) -> str | None:
    from fr.placement.quiet import read_switch

    try:
        return paths.QUIET if read_switch(root) is not None else paths.REPO
    except SettingsError:
        return None  # an unreadable switch is the command's own refusal to make


def marker_drift(root: Path) -> Drift | None:
    """The workspace recorded a placement the switch no longer names. Filesystem only."""
    from fr.isolation.marker import marker_at

    marker = marker_at(Path(root))
    if not marker:
        return None
    recorded = marker.get("placement", paths.REPO)
    if not isinstance(recorded, str) or recorded == paths.STEALTH:
        return None  # stealth is chosen per run (R24): no switch speaks for it
    current = _current(Path(root))
    if current is None or current == recorded:
        return None
    return Drift(recorded, current)


def _git(root: Path, *args: str) -> str | None:
    from fr.git import git_answer

    try:
        done = git_answer(root, *args)
    except GitUnavailableError:
        return None
    return done.stdout if done.returncode == 0 else None


def _base(root: Path) -> str | None:
    from fr.placement.merged import default_ref

    ref, _ = default_ref(root)
    if ref is None:
        return None
    out = _git(root, "merge-base", "HEAD", ref)
    return out.strip() if out else None


def branch_files(root: Path) -> tuple[str | None, list[str]]:
    """(the branch's base on the default ref, the placement-bound paths the branch
    changed since it left it)."""
    base = _base(root)
    if base is None:
        return None, []
    # `d` excluded: a deletion carries no fr artifact anywhere (review p7-r3), so the
    # move's own removal branch, and a branch that drops a stale file, are not drift.
    out = _bytes(root, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=d", base, "HEAD")
    names = [n for n in os.fsdecode(out).split("\0") if n and paths.placement_bound(n)]
    return base, sorted(names)


FETCH_HINT: Final = "fetch `origin/fr` and the default branch (`fetch-depth: 0` in CI)"


def refs_problem(root: Path) -> str | None:
    """Why this checkout cannot see what drift detection reads (the default ref and its
    history, and so `origin/fr` too), or None. A repo with no remote has no placement to
    drift from (R23: no origin is `repo`)."""
    from fr.git import GitRefusal, remote_name
    from fr.placement.merged import default_ref

    try:
        remote = remote_name(root)
    except GitUnavailableError:
        return None
    if remote is None or isinstance(remote, GitRefusal):
        return None
    if (_git(root, "rev-parse", "--is-shallow-repository") or "").strip() == "true":
        return "this clone is shallow (`origin/fr` and the default branch's history are missing)"
    ref, why = default_ref(root)
    if ref is None:
        return why or "no default ref"
    return None


def _refs_checked(root: Path) -> None:
    """Review p7-r7: detection never fails open silently. Under a CI marker a checkout that
    cannot see the refs refuses (exit 2), the posture of `fr acceptance check`; anywhere
    else it warns on stderr and goes on."""
    import sys

    from fr.artifacts.trigger import in_ci

    problem = refs_problem(root)
    if problem is None:
        return
    text = f"placement drift cannot be checked: {problem}; {FETCH_HINT}"
    if in_ci():
        raise DriftError(text)
    print(f"warning: {text}", file=sys.stderr)


def return_copy(root: Path, names: list[str]) -> bool:
    """Is this branch `fr placement move --to repo`'s copy back into the repo (review
    p7-r3)? Recognised by structure, never by a marker the branch could assert: its tree
    holds EXACTLY what `fr` holds for the merged features, path for path and byte for byte
    (the same reading the move copies from), and the fr files it adds are among them. So it
    carries nothing `fr` does not already hold as merged history."""
    try:
        tip = _sha(root, paths.MEMORY_REF)
        if tip is None:
            return False
        copy = move_back.whole(root, tip, root).files
        if not copy or not set(names) <= set(copy):
            return False
        return _files(root, "HEAD", keep=copy.__contains__) == copy
    except SettingsError:
        return False


def branch_drift(root: Path) -> Drift | None:
    """Under quiet or stealth, the branch's own tree carries fr artifacts."""
    root = Path(root)
    _refs_checked(root)
    try:
        placement = paths.outside_repo(root)
    except SettingsError:
        return None
    if placement is None:
        return None
    # Only what the branch adds or changes (R46's tripwire fails a PR that ADDS one, review
    # p4-r8): the default branch's own tree between the switch and the removal PR is not.
    _, names = branch_files(root)
    if not names:
        return None
    if placement == paths.QUIET and return_copy(root, names):
        return None
    return Drift(paths.REPO, placement, tuple(names))


def detect(root: Path, *, deep: bool = True) -> Drift | None:
    """The branch's drift: the workspace's always, the branch tree's with *deep*."""
    return marker_drift(Path(root)) or (branch_drift(Path(root)) if deep else None)


def rewrite_command(names: list[str], since: str) -> str:
    """A non-interactive git command that drops *names* from every commit in
    `since..HEAD` (review pr1431-r1): what the operator runs under stealth, where fr never
    commits on, or pushes, the product branch itself. Every path is shell-quoted twice
    (once for `--index-filter`'s own shell, once for the operator's)."""
    import shlex

    inner = "git rm -q --cached --ignore-unmatch -- " + " ".join(shlex.quote(n) for n in names)
    return (
        "FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch --prune-empty --index-filter "
        f"{shlex.quote(inner)} -- {since}..HEAD"
    )


def refusal(found: Drift) -> str:
    if found.files and found.current == paths.STEALTH:
        listed = ", ".join(found.files[:3]) + (" ..." if len(found.files) > 3 else "")
        # Review pr1431-r1: under stealth no fr command commits on, or pushes, the product
        # branch to cure this, so the refusal names the rewrite, never a command that
        # would push a commit to the target.
        return (
            f"placement drift: the repo is placement: stealth, and this branch's own tree "
            f"carries fr files ({listed}); no fr file reaches the target (R24). fr "
            "never commits on, or pushes, this branch to take them out: remove them from "
            "the commits that add them before anything is pushed (rewrite those unpushed "
            "commits, e.g. with `git rebase` or `git filter-branch --index-filter`); fr "
            "keeps its own copy in the tracking repo"
        )
    if found.files:
        listed = ", ".join(found.files[:3]) + (" ..." if len(found.files) > 3 else "")
        what = (
            f"the repo is placement: {found.current}, and this branch's own tree carries fr "
            f"artifacts ({listed}), which never reach a product branch under it (R23, R24)"
        )
    else:
        what = (
            f"this workspace was set up under placement: {found.recorded}, and the repo is "
            f"now placement: {found.current}, so its branch's artifacts are in the wrong place"
        )
    return (
        f"placement drift: {what}. Run `{COMMAND}` in its workspace: it moves them as its "
        "own commit on each side and pushes them where they belong (R28). fr does not "
        "migrate them anywhere else, CI included"
    )


def refuse(root: Path, command: str, *, deep: bool = True) -> None:
    """Raise `DriftError` naming `fr placement migrate-branch` when the branch drifted."""
    found = detect(Path(root), deep=deep)
    if found is not None:
        raise DriftError(f"{command}: {refusal(found)}")


# --- fr placement migrate-branch ----------------------------------------------------------


def _run(root: Path, *args: str) -> str:
    from fr.git import git_answer

    done = git_answer(root, *args)
    if done.returncode != 0:
        raise SettingsError(f"{COMMAND}: `git {' '.join(args)}` failed: {done.stderr.strip()}")
    return done.stdout


def _remote(root: Path) -> str:
    from fr.commands.push_cmd import remote_of

    try:
        return remote_of(root)
    except PushRefusedError as e:
        raise SettingsError(f"{COMMAND}: {e}") from e


_OFF_SUBJECT: Final = "chore(placement): move fr artifacts off {branch}"
_INTO_SUBJECT: Final = "chore(fr): migrate {branch}'s artifacts to placement repo"


def _migration_pending(root: Path, branch: str, remote: str) -> bool:
    """A commit `migrate-branch` made on *branch* that *remote* does not hold yet (review
    p7-r2): a run killed between its commits and its push leaves one, and the re-run,
    finding nothing left to move, must still push it."""
    tracking = f"refs/remotes/{remote}/{branch}"
    since = tracking if _git(root, "rev-parse", "--verify", "--quiet", tracking) else _base(root)
    if since is None:
        return False
    subjects = (_git(root, "log", "--format=%s", f"{since.strip()}..HEAD") or "").splitlines()
    mine = (_OFF_SUBJECT.format(branch=branch), _INTO_SUBJECT.format(branch=branch))
    return any(s.startswith(mine) for s in subjects)


def _prompt() -> Prompt:
    """The operator's terminal; tests replace this factory."""
    from fr.ops.apply import TtyPrompt

    return TtyPrompt()


def _approve_push(gate: RemoteWriteGate, branch: str) -> None:
    """The remote-write gate before a product-branch push (spec
    2026-11-30-push-settings-gate R4): a refusal is this command's own, exit 2."""
    from fr.git_policy.writer import RemoteWrite, RemoteWriteRefused

    try:
        gate.approve([RemoteWrite("push", branch)])
    except RemoteWriteRefused as e:
        raise SettingsError(
            f"{COMMAND}: stopped before pushing {branch}: {e}; re-run `{COMMAND}` at a "
            "terminal to continue"
        ) from e


def _branch_fragments(
    root: Path, base: str, branch: str
) -> list[tuple[str, change_model.Fragment]]:
    """The change fragments of fr's shape (`move.is_fragment`) the branch ADDED below
    `.changes/` since it left the default ref: `(path, fragment)`. A foreign file there
    (another tool's) is not fr's and stays. More than one is refused: a feature has one."""
    from fr.change import model as change_model
    from fr.placement.move import CHANGES_DIR, is_fragment

    out = _bytes(
        root, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=A", base, "HEAD", "--",
        f"{CHANGES_DIR}/",
    )  # fmt: skip
    wanted = [n for n in os.fsdecode(out).split("\0") if n]
    if not wanted:
        return []
    at_head = _files(root, "HEAD", keep=set(wanted).__contains__)
    found: list[tuple[str, change_model.Fragment]] = []
    for rel in sorted(wanted):
        if rel not in at_head or not is_fragment(rel, at_head[rel][1]):
            continue
        try:
            found.append((rel, change_model.parse(at_head[rel][1].decode(), rel)))
        except (change_model.ChangeError, UnicodeDecodeError) as e:
            raise SettingsError(f"{COMMAND}: {rel} is not a valid change fragment: {e}") from e
    if len(found) > 1:
        raise SettingsError(
            f"{COMMAND}: {branch} adds {len(found)} change fragments "
            f"({', '.join(r for r, _ in found)}); a feature has one: remove all but one"
        )
    return found


def _placement_branch(root: Path, placement: str) -> Place:
    """The placement branch as the checkout that fr writes it in has it now, for one more commit
    on top: under quiet with what other sessions committed there and did not push yet."""
    from fr.placement import quiet, stealth

    if placement == paths.QUIET:
        top, base = quiet.ensure_worktree(root), ""
        branch, name = quiet.QUIET_BRANCH, "the `fr` branch"
    else:
        space = stealth.stealth_space(root)
        top, base = space.root.parent, space.root.name
        found = stealth.marker_tracking(root)
        assert found is not None  # noqa: S101 — its marker is what says stealth
        branch, name = found[0].branch, f"{base}/ of {found[0].text}"
    return Place(placement, top, branch, base, _sha(top, "HEAD") or "", name)


def _carry(
    root: Path, placement: str, branch: str, files: Mapping[str, File], change: bytes | None,
    message: str, emit: Callable[[str], None], *, attempt: CarryPush | None = None,
) -> bool:  # fmt: skip
    """Put *files*, and the change fragment, on the placement branch as *branch*'s feature, in one
    commit; under stealth it is pushed too. Whether there was anything to put."""
    from fr.artifacts.commit import claim_base
    from fr.git_policy.templates import fr_message
    from fr.placement import stealth, unconverted
    from fr.placement.quiet import fr_worktree_lock

    message = fr_message(root, message, of_run=False)  # a half-written tree has no run to read
    shared = attempt.shared if attempt else stealth.stealth_space(root).root.parent
    with nullcontext() if attempt else fr_worktree_lock(shared):
        found = stealth.marker_tracking(root)
        if placement == paths.STEALTH and found is not None:
            stealth.sync(shared, found[0])
        place = _placement_branch(root, placement)
        if attempt and place.tip != attempt.original_fr:
            raise SettingsError("fr moved before the carry")
        sha = into_clean(place, root, branch, claim_base(root), files, change, message, emit)
        if sha is None:
            return False
        if placement == paths.STEALTH:
            assert found is not None  # noqa: S101
            _push_stealth(root, found[0], place, sha)
            stealth.sync(shared, found[0])
        else:
            from fr.git_policy import vouch

            assert attempt is not None  # noqa: S101 — quiet holds the lock through the push
            attempt.carry = sha
            vouch.move(shared, place.tip, sha)
            vouch.made(shared, sha)
    unconverted.clear()
    return True


def _push_stealth(root: Path, ref: StealthRef, place: Place, sha: str) -> None:
    """*sha* on the tracking branch, compare-and-swap. The privacy guard is held here, at the
    push: the push itself asks nothing."""
    from fr.placement import stealth
    from fr.triage.gitseam import GitError, PushRefusedError, push_ref_cas

    stealth.check_privacy(ref, stealth.origin_url(root), target_root=root)
    expected = _sha(place.repo, stealth._remote_ref(ref))
    try:
        landed = push_ref_cas(place.repo, "origin", sha, place.ref, expected_old=expected)
    except (PushRefusedError, GitError) as e:
        raise SettingsError(f"{COMMAND}: {place.name} refused the copy: {str(e).strip()}") from e
    if not landed:
        raise SettingsError(f"{COMMAND}: {place.name} moved meanwhile; run `{COMMAND}` again")


_FAILURES = (
    SettingsError,
    PushRefusedError,
    GitUnavailableError,
    OSError,
    subprocess.SubprocessError,
    UnicodeError,
    KeyboardInterrupt,
)


def _status(root: Path, names: list[str]) -> str:
    return _run(root, "--literal-pathspecs", "status", "--porcelain", "--no-renames",
                "--untracked-files=all", "--ignored", "--", *names).rstrip()  # fmt: skip


def _on_branch(root: Path, branch: str) -> None:
    if _run(root, "symbolic-ref", "-q", "HEAD").strip() != f"refs/heads/{branch}":
        raise SettingsError(f"{root} no longer has {branch} checked out")


def _remove(
    root: Path, branch: str, base: str, names: list[str], subject: str, attempt: CarryPush
) -> None:
    """Replace only the clean carried paths with their base versions (including deletions)."""
    dirty = _status(root, names)
    if dirty:
        raise SettingsError(f"uncommitted changes in the files to migrate: {dirty}")
    before = attempt.product
    _on_branch(root, branch)
    if _run(root, "rev-parse", "HEAD").strip() != before:
        raise SettingsError("the product branch moved before removal")
    attempt.removing = True
    _run(root, "--literal-pathspecs", "restore", "--source", base, "--staged", "--worktree",
         "--", *names)  # fmt: skip
    # This is a product commit. Its hooks and signing policy apply.
    # --literal-pathspecs would export GIT_LITERAL_PATHSPECS into the product hooks.
    _run(root, "commit", "-q", "-m", subject, "--", *(f":(literal){n}" for n in names))
    _on_branch(root, branch)
    tip = _run(root, "rev-parse", "HEAD").strip()
    changed = os.fsdecode(_bytes(root, "diff", "--no-renames", "--name-only", "-z", before, tip))
    if _run(root, "show", "-s", "--format=%P", tip).strip() != before or set(
        changed.rstrip("\0").split("\0")
    ) != set(names):
        raise SettingsError(f"the product branch moved or a hook changed the removal: {tip}")
    _run(root, "--literal-pathspecs", "diff", "--quiet", base, tip, "--", *names)
    attempt.product = tip


def _undo_removal(
    root: Path, branch: str, start: str, end: str, base: str, names: list[str]
) -> None:
    from fr.git_policy.vouch import move

    _on_branch(root, branch)
    if end != start:
        move(root, end, start, name=branch)
        return
    if _run(root, "rev-parse", "HEAD").strip() != start:
        raise SettingsError("product HEAD moved before rollback")
    if not _status(root, names):
        return
    # A refused commit can leave our staged removal, but a hook can also have edited
    # these files. Only put back the exact state we wrote. Never reset a whole index.
    _run(root, "--literal-pathspecs", "diff", "--cached", "--quiet", base, "--", *names)
    _run(root, "--literal-pathspecs", "diff", "--quiet", "--", *names)
    if _run(root, "--literal-pathspecs", "ls-files", "--others", "--", *names):
        raise SettingsError("a removed file was recreated")
    _run(root, "--literal-pathspecs", "restore", "--source", start, "--staged", "--worktree",
         "--", *names)  # fmt: skip


@contextmanager
def _migration(root: Path, branch: str, base: str, names: list[str]) -> Iterator[CarryPush]:
    """Own only this attempt's changes. Keep the shared lock until publication or recovery."""
    from fr.git_policy import vouch
    from fr.placement import quiet, unconverted

    shared = quiet.ensure_worktree(root)
    with quiet.fr_worktree_lock(shared):
        quiet.fast_forward(root)
        _on_branch(root, branch)
        start = _run(root, "rev-parse", "HEAD").strip()
        old_fr = _run(shared, "rev-parse", "HEAD").strip()
        attempt = CarryPush(shared, start, old_fr)
        status = ("status", "--porcelain", "--untracked-files=all", "--no-renames")
        initial = set(_run(shared, *status).splitlines())
        dirty = _status(root, names)
        if dirty:
            raise SettingsError(f"{COMMAND}: uncommitted changes in the files to migrate: {dirty}")
        try:
            yield attempt
        except _FAILURES as exc:
            problems = []
            if attempt.publication in ("not attempted", "refused"):
                try:
                    if attempt.removing:
                        _undo_removal(root, branch, start, attempt.product, base, names)
                    if attempt.paired:
                        attempt.pair(root, branch, keep=False)
                    tip = attempt.record or attempt.carry
                    if tip and _run(shared, "rev-parse", "HEAD").strip() != old_fr:
                        vouch.move(shared, tip, old_fr)
                        unconverted.clear()
                        for made in (attempt.record, attempt.carry):
                            if made and _sha(shared, f"{vouch.MADE}{made}") == made:
                                _run(shared, "update-ref", "-d", f"{vouch.MADE}{made}", made)
                except _FAILURES as error:
                    problems.append(str(error))
            else:
                problems.append("kept both local tips; check the remote before retrying")
            for tree, label, old in ((root, branch, start), (shared, "fr", old_fr)):
                try:
                    now = _run(tree, "rev-parse", "HEAD").strip()
                    changes = (
                        _status(tree, names)
                        if tree == root
                        else "\n".join(sorted(set(_run(tree, *status).splitlines()) - initial))
                    )
                    if now != old or changes or problems:
                        problems.append(
                            f"{label} at {now} (was {old}) in {tree}: {changes or 'clean'}"
                        )
                except _FAILURES as error:
                    problems.append(f"{label} in {tree}: cannot inspect residue: {error}")
            result = (
                "rolled back"
                if not problems
                else (
                    f"residue (carry {attempt.carry}, "
                    f"removal {attempt.product if attempt.product != start else None}, "
                    f"record {attempt.record}): " + "; ".join(problems)
                )
            )
            message = (
                f"{COMMAND}: {exc}; publication {attempt.publication}; {result}. "
                f"Run `{COMMAND}` again after resolving the refusal"
            )
            if isinstance(exc, KeyboardInterrupt):
                raise KeyboardInterrupt(message) from exc
            raise SettingsError(message) from exc


@contextmanager
def _retry_pair(root: Path, branch: str, product: str, metadata: str) -> Iterator[CarryPush]:
    """The earlier attempt already recorded the head. Never record again or roll it back."""
    from fr.placement import quiet

    shared = quiet.ensure_worktree(root)
    attempt = CarryPush(shared, product, metadata, paired=True)
    try:
        with quiet.fr_worktree_lock(shared):
            _on_branch(root, branch)
            if _sha(root, "HEAD") != product or _sha(shared, "HEAD") != metadata:
                raise SettingsError("a local tip moved since the pending push")
            yield attempt
    except _FAILURES as exc:
        message = (
            f"{COMMAND}: {exc}; publication {attempt.publication}; pending {branch} {product} "
            f"and fr {metadata}; inspect both branches before retrying `{COMMAND}`"
        )
        if isinstance(exc, KeyboardInterrupt):
            raise KeyboardInterrupt(message) from exc
        raise SettingsError(message) from exc


@dataclass(frozen=True)
class _Profiles:
    """What the branch did to the old profiles file, whose place under quiet is `fr-config`."""

    drop: tuple[str, ...] = ()
    """The file, when the configuration branch says what the branch says already."""
    propose: str | None = None
    """What the configuration branch is to say, by a pull request there."""


def _changed_profiles(root: Path, base: str) -> bool:
    from fr.config.migrate import LEGACY_PROFILES

    return bool(_bytes(root, "diff", "--name-only", "--no-renames", "--diff-filter=d", base,
                       "HEAD", "--", LEGACY_PROFILES))  # fmt: skip


def _profiles(root: Path) -> _Profiles:
    """The branch's change of `.devcontainer/fr-profiles.yaml` (gh#2178), judged before anything
    is written. The default branch has no such file once the configuration moved, so the change
    can land only on the configuration branch, and only by review."""
    from fr.artifacts.registry import ArtifactError
    from fr.config import migrate as config
    from fr.config.space import CONFIG_BRANCH

    old = config.LEGACY_PROFILES
    base = _base(root)
    if base is None or not _changed_profiles(root, base):
        return _Profiles()
    if dirty := _status(root, [old]):
        raise SettingsError(f"{COMMAND}: uncommitted changes in the files to migrate: {dirty}")
    texts = {}
    try:
        for at in (base, "HEAD"):
            found = _files(root, at, keep={old}.__contains__)
            if old in found:
                texts[at] = config.profiles_at_new_place(root, found[old][1].decode())
    except (ArtifactError, UnicodeDecodeError) as e:
        raise SettingsError(f"{COMMAND}: refused: {old}: {e}; nothing was written") from e
    writer = config.QuietWriter(root)
    writer.fetch()
    there = writer.tip(config.rel("profiles.yaml"))
    if there == texts["HEAD"] or texts["HEAD"] == texts.get(base):  # no change but fr's stamp
        return _Profiles(drop=(old,))
    if there is None or there == texts.get(base):
        return _Profiles(propose=texts["HEAD"])
    raise SettingsError(
        f"{COMMAND}: refused: this branch changed {old}, and {config.rel('profiles.yaml')} on "
        f"`{CONFIG_BRANCH}` changed too. fr will not choose between them: put this branch's change "
        f"into that file with a pull request to `{CONFIG_BRANCH}`, take it out of this branch "
        f"(`git checkout {base[:12]} -- {old}`, or `git rm` for a file it added), commit, and run "
        f"`{COMMAND}` again; nothing was written"
    )


def _propose_profiles(root: Path, text: str, emit: Callable[[str], None]) -> None:
    """Ask for the change on the configuration branch. The file stays on the branch until that
    is merged, as in every move to the configuration space (S1 R10)."""
    from fr.config import migrate as config
    from fr.config.change import describe

    new = config.rel("profiles.yaml")
    branch = _run(root, "branch", "--show-current").strip()
    message = f"chore(fr): change {new} as {branch} did"
    try:
        opened = config.QuietWriter(root).propose(new, text, message)
    except SettingsError as e:
        raise SettingsError(
            f"{COMMAND}: the branch's artifacts are migrated; its change of "
            f"{config.LEGACY_PROFILES} is not: {e}. Run `{COMMAND}` again"
        ) from e
    emit(
        f"{config.LEGACY_PROFILES}: {describe(opened)} with this branch's change of it, as {new}. "
        f"Once that is merged, run `{COMMAND}` again: it takes the old file off this branch"
    )


def _carried(
    root: Path, branch: str, base: str, names: list[str], source: str, files: Mapping[str, File],
    change: bytes | None, attempt: CarryPush, said: list[str],
) -> list[str]:  # fmt: skip
    """One attempt to quiet: the carry, the removal, and the push of both."""
    from fr.git_policy.product import push_product_branch

    if attempt.product != source:
        raise SettingsError("the product branch moved while preparing the carry")
    if files or change is not None:
        message = f"chore(fr): migrate {branch}'s artifacts to placement {paths.QUIET}"
        _carry(root, paths.QUIET, branch, files, change, message, said.append, attempt=attempt)
    subject = f"{_OFF_SUBJECT.format(branch=branch)} (placement {paths.QUIET}, R28)"
    _remove(root, branch, base, names, subject, attempt)
    return push_product_branch(root, _remote(root), branch, carry=attempt)


def _into_outside(
    root: Path, branch: str, current: str, emit: Callable[[str], None], gate: RemoteWriteGate
) -> str | None:
    """The branch's own fr artifacts into its quiet feature root, and off the branch: one
    commit on each side, then both pushed (stealth is `_into_stealth`'s). Idempotent
    mid-step: a re-run with nothing left to move still pushes what an earlier run
    committed. What the configuration branch is still to be asked for (`_Profiles.propose`)."""
    from fr.git_policy.product import push_product_branch
    from fr.git_policy.push import fr_pending

    if current != paths.QUIET:  # stealth never commits on the product branch (pr1431-r1)
        raise SettingsError(f"{COMMAND}: internal: into placement {current} is not quiet")

    source = _sha(root, "HEAD")
    # Hooks may freely rewrite the removal subject. Remember the exact unacknowledged
    # tip independently of the message, across process exits and lost push replies.
    previous = _sha(root, f"refs/fr/migrate-branch/{branch}")
    metadata = _sha(root, f"refs/fr/migrate-metadata/{branch}")
    remote = _remote(root)
    if previous or metadata:
        if not previous or not metadata:
            raise SettingsError(
                f"{COMMAND}: incomplete pending pair: {branch} {previous}, fr {metadata}"
            )
        _approve_push(gate, branch)
        with _retry_pair(root, branch, previous, metadata) as attempt:
            pushed = push_product_branch(root, remote, branch, carry=attempt)
        emit(f"pushed the migration of {branch} an earlier run committed: {' and '.join(pushed)}")
        # Judged by another run, with nothing pending: a refusal's remedy moves the tip.
        if (since := _base(root)) is not None and _changed_profiles(root, since):
            emit(f"run `{COMMAND}` again for this branch's change of its profiles file")
        return None
    profiles = _profiles(root)
    said: list[str] = []
    base, names = branch_files(root)
    fragments = _branch_fragments(root, base, branch) if base is not None else []
    if base is not None and (names or fragments or profiles.drop):
        from fr.change import model as change_model

        refuse_foreign(names, f"branch {branch}")
        # Read from git, never the working tree: a symlinked artifact refuses (its target
        # could be any file on the host) instead of being copied into the other placement.
        if not source:
            raise SettingsError(f"{COMMAND}: cannot read the product tip")
        at_head = _files(root, source, keep=set(names).__contains__)
        # R54: the fragment is the feature's `change-fragment` artifact now
        change = change_model.dump(fragments[0][1]).encode() if fragments else None
        names = [*names, *(rel for rel, _ in fragments), *profiles.drop]
        _approve_push(gate, branch)
        kept: CarryPush | None = None
        try:
            with _migration(root, branch, base, names) as attempt:
                kept = attempt
                pushed = _carried(root, branch, base, names, source, at_head, change, attempt, said)
        except _FAILURES:
            if kept is not None and kept.publication not in ("not attempted", "refused"):
                for line in said:  # both commits are kept, and the retry only pushes them
                    emit(line)
            raise
    else:
        code = _migration_pending(root, branch, remote)
        if not code and not fr_pending(root, remote):
            emit(f"nothing to migrate: {branch} carries no fr artifact (placement {current})")
            return profiles.propose
        if code:
            _approve_push(gate, branch)
        try:
            pushed = push_product_branch(root, remote, branch, code=code)
        except PushRefusedError as e:
            raise SettingsError(f"{COMMAND}: retry the pending push with `{COMMAND}`: {e}") from e
    for line in said:  # true only now: a refused push takes the carry back
        emit(line)
    what = f"migrated {len(names)} artifact(s) of {branch}" if names else (
        f"pushed the migration of {branch} an earlier run committed"
    )  # fmt: skip
    emit(f"{what} to placement {current}; pushed {' and '.join(pushed) or 'nothing new'}")
    return profiles.propose


def _into_stealth(root: Path, branch: str, emit: Callable[[str], None]) -> None:
    """Stealth (review pr1431-r1): copy the branch's own fr artifacts to its feature root in
    the tracking repo (a commit there, pushed there), and NEVER commit on, or push, the
    product branch: R24 lets only the code commits reach the target, and a removal commit
    is itself a commit naming fr. So when the branch carries fr files this refuses after
    the copy, naming the unpushed commits that carry them and a command that rewrites
    them, or saying plainly that pushed ones have already reached the target."""
    from fr.git_policy.push import commits_the_push_adds
    from fr.placement.stealth import fr_paths_in

    base, names = branch_files(root)
    if base is None or not names:
        emit(f"nothing to migrate: {branch} carries no fr artifact (placement stealth)")
        return
    refuse_foreign(names, f"branch {branch}")
    # From git, never the working tree: a symlinked artifact refuses (p7 hardening).
    at_head = _files(root, "HEAD", keep=set(names).__contains__)
    said: list[str] = []
    copied = bool(at_head) and _carry(
        root, paths.STEALTH, branch, at_head, None,
        f"chore(fr): copy {branch}'s artifacts into the tracking repo", said.append,
    )  # fmt: skip
    for line in said:
        emit(line)
    if copied:
        emit(f"copied {len(at_head)} artifact(s) of {branch} into the tracking repo")
    remote = _remote(root)
    try:
        unpushed = commits_the_push_adds(root, remote, branch)
    except PushRefusedError as e:
        raise SettingsError(f"{COMMAND}: {e}") from e
    carrying = [sha for sha in unpushed if fr_paths_in(root, [sha])]
    listed_remote = _git(root, "ls-remote", "--heads", remote, f"refs/heads/{branch}") or ""
    remote_sha = listed_remote.split()[0] if listed_remote.split() else None
    pushed_files: list[str] = []
    if remote_sha is not None:
        reached = (_git(root, "rev-list", "--reverse", remote_sha, "--not", base) or "").split()
        pushed_files = fr_paths_in(root, reached)
    problems: list[str] = []
    if carrying:
        files = fr_paths_in(root, carrying)
        subjects = [
            f"  {sha[:12]} {(_git(root, 'show', '-s', '--format=%s', sha) or '').strip()}"
            for sha in carrying
        ]
        problems.append(
            f"under placement stealth fr never commits on, or pushes, {branch} (R24), and "
            f"{len(carrying)} unpushed commit(s) carry fr files "
            f"({', '.join(files[:5])}{' ...' if len(files) > 5 else ''}):\n"
            + "\n".join(subjects)
            + "\nRewrite them before anything is pushed, for example:\n  "
            + rewrite_command(files, remote_sha or base)
            + "\nthen run `fr push`"
        )
    if pushed_files:
        problems.append(
            f"{', '.join(pushed_files[:5])}{' ...' if len(pushed_files) > 5 else ''} "
            f"have already reached the target: {remote}/{branch} holds them in its history. "
            "fr cannot take them back (that needs a force push, which fr never makes)"
        )
    if problems:
        raise SettingsError(f"{COMMAND}: " + "\n".join(problems))
    emit(f"nothing left to rewrite: {branch} pushes only code (placement stealth)")


def _refuse_stealth_bound(root: Path) -> None:
    """Review p7-r6: no fr artifact is ever written into a branch whose repo is bound to
    stealth (R24): a stealth workspace, or a repo a move to stealth is in progress on."""
    import json

    from fr.placement import stealth
    from fr.placement.move import state_path

    bound = paths._marker_placement(root) == paths.STEALTH or (
        stealth.marker_tracking(root) is not None
    )
    try:
        state = state_path(root)
        if state.is_file() and json.loads(state.read_text()).get("to") == paths.STEALTH:
            bound = True
    except SettingsError, ValueError, OSError:
        bound = True  # an unreadable move state is no evidence the repo is not stealth
    if bound:
        raise SettingsError(
            f"{COMMAND}: refused: this repo is bound to stealth (a stealth workspace, or a "
            "move to stealth in progress), and no fr artifact reaches a stealth target's "
            "branch (R24); nothing was written"
        )


def _into_repo(root: Path, branch: str, emit: Callable[[str], None], gate: RemoteWriteGate) -> None:
    """The branch's quiet feature root back into its tree (repo layout), and off `fr`:
    one commit on each side, the placement recorded last (so a crash re-runs), pushed.
    The placement is recorded only once nothing is left unpushed (review p7-r2)."""
    from fr.git_policy.product import push_product_branch
    from fr.git_policy.push import atomic_push, fr_pending
    from fr.git_policy.templates import fr_message
    from fr.git_policy.vouch import fr_head, made_since
    from fr.placement import quiet
    from fr.placement.move import record_placement

    _refuse_stealth_bound(root)
    frwt = quiet.worktree_path(root)
    remote = _remote(root)
    moved = 0
    fid: str | None = None
    if (frwt / ".git").exists():
        quiet.fast_forward(root)
        tip = _sha(frwt, "HEAD") or ""
        layout = move_back.reading(frwt, tip, "", root, paths.QUIET)
        fid = layout.feature_of_branch(branch)
        if fid is not None and layout.index.entries[fid].merged:
            fid = None  # a merged feature is history: `fr placement move` carries it
    if fid is not None:
        prefix = layout.name_of(layout.place(fid))
        # From git (the fr worktree's HEAD), never the working tree: a symlink refuses. Only fr
        # artifacts reach the product branch (review p7-r5): anyone who can push to `fr` could
        # otherwise plant `.github/workflows/x.yml` here.
        held = move_back.files_at(frwt, tip, prefix)
        files = move_back.feature_files(layout, fid, held).files
        start = _run(root, "rev-parse", "HEAD").strip()
        _on_branch(root, branch)
        if files and (dirty := _status(root, list(files))):
            raise SettingsError(f"{COMMAND}: uncommitted changes in the files to copy: {dirty}")
        written: list[str] = []
        for rel, (mode, data) in sorted(files.items()):
            target = inside(root, rel)
            if target.is_file() and target.read_bytes() == data:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            if mode == "100755":
                target.chmod(0o755)
            written.append(rel)
        if written:
            paths_written = [f":(literal){n}" for n in written]
            _run(root, "add", "--", *paths_written)
            index = ("ls-files", "--stage", "--", *paths_written)
            staged = _run(root, *index)
            try:
                subject = f"{_INTO_SUBJECT.format(branch=branch)} (R28)"
                _run(root, "commit", "-q", "-m", subject, "--", *paths_written)
            except _FAILURES as exc:
                _on_branch(root, branch)
                if (
                    _sha(root, "HEAD") != start
                    or _run(root, *index) != staged
                    or any(
                        not (root / n).is_file()
                        or (root / n).is_symlink()
                        or (root / n).read_bytes() != files[n][1]
                        for n in written
                    )
                ):
                    raise SettingsError(
                        f"{exc}; changed during commit; left {written} in {root}"
                    ) from exc
                _run(root, "diff", "--quiet", "--", *paths_written)
                _run(
                    root,
                    "restore",
                    "--source",
                    start,
                    "--staged",
                    "--worktree",
                    "--",
                    *paths_written,
                )
                raise
        move_check.run_to_product(root, layout, fid)  # before anything leaves `fr` or is pushed
        with quiet.fr_worktree_lock(frwt):
            if _tree(frwt, "HEAD", f"{prefix}/") != _tree(frwt, tip, f"{prefix}/"):
                raise SettingsError(
                    f"{COMMAND}: {prefix} changed on `fr` while it was copied; nothing was taken "
                    f"off `fr`: run `{COMMAND}` again"
                )
            _run(frwt, "rm", "-r", "-q", "--", prefix)
            message = fr_message(root, f"chore(fr): {fid} migrated to placement repo (R28)",
                                 of_run=False)  # fmt: skip
            fr_tip = fr_head(frwt)
            _run(frwt, *quiet.PLACEMENT_COMMIT, "-q", "-m", message, "--", prefix)
            made_since(frwt, fr_tip)  # fr's own commit: the push vouches for it (gh#2057)
        moved = len(files)
    code = moved > 0 or _migration_pending(root, branch, remote)
    fr_side = (frwt / ".git").exists() and fr_pending(root, remote)
    if code or fr_side:
        if code:
            _approve_push(gate, branch)
        try:
            if code:
                push_product_branch(root, remote, branch)
            if fr_side:
                atomic_push(root, frwt, remote, branch, code=False)
        except PushRefusedError as e:
            raise SettingsError(f"{COMMAND}: the commits are made; push them: {e}") from e
        what = f"migrated {moved} artifact(s) of {branch}" if moved else (
            f"pushed the migration of {branch} an earlier run committed"
        )  # fmt: skip
        emit(f"{what} back to placement repo; pushed")
    else:
        emit(f"nothing to move: {branch} has no feature on `fr`")
    record_placement(root, paths.REPO)


def migrate_branch(root: Path, *, emit: Callable[[str], None] = print) -> None:
    """Move this workspace branch's artifacts to the repo's current placement (R28).
    Refuses outside a valid workspace; a branch with nothing to move is a no-op."""
    from fr.isolation.marker import marker_at, valid_workspace
    from fr.placement.move import record_placement
    from fr.placement.quiet import head_branch

    root = Path(root)
    branch = head_branch(root)
    verdict = valid_workspace(root, branch)
    marker = marker_at(root)
    if not verdict.ok or marker is None:
        raise SettingsError(
            f"{COMMAND}: run it in a valid workspace (the fr-isolation worktree of the branch "
            f"it migrates): {verdict.reason or 'no marker'}"
        )
    if branch is None:
        raise SettingsError(f"{COMMAND}: HEAD is detached; switch to the workspace's branch")
    recorded = marker.get("placement", paths.REPO)
    if recorded == paths.STEALTH:
        current = paths.STEALTH
    else:
        found = _current(root)
        if found is None:
            raise SettingsError(
                f"{COMMAND}: the quiet switch (origin/fr-config, or the old origin/fr) "
                "cannot be read"
            )
        current = found
    if current == paths.STEALTH:
        _into_stealth(root, branch, emit)  # pushes no product branch: never asks
        return
    from fr.git_policy.writer import gate_for

    if current == paths.QUIET:
        gate = gate_for(root, prompt=_prompt())
        if recorded != current:
            record_placement(root, current)
        try:
            propose = _into_outside(root, branch, current, emit, gate)
        except _FAILURES:
            if recorded != current:
                record_placement(root, recorded)
            raise
        if propose is not None:
            _propose_profiles(root, propose, emit)
    elif recorded == paths.QUIET:
        _into_repo(root, branch, emit, gate_for(root, prompt=_prompt()))
    else:
        emit(f"nothing to migrate: {branch} already follows placement {current}")
