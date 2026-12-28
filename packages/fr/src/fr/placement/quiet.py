"""The quiet placement (spec 2026-11-04-repo-feature-settings R2, R23; §3.E).

**The switch.** A repo is quiet when its remote has an orphan branch `fr-config` whose
`.fr/settings.yaml` says `placement: quiet`. fr reads it from
`refs/remotes/origin/fr-config`, by the commit that ref names, never a working tree, and
fetches it with `origin/fr` at `fr isolation up` and `fr run start` (`fetch_switch`),
refusing both when `origin` is unreachable. The old location, `settings.yaml` at the root
of `fr`, is refused since fr 9.2. A repo with no `origin` is `repo`, whatever local
branches it has.

**The worktree.** Under quiet every artifact lives in a second worktree of `fr`, at
`~/.cache/fr/worktrees/<repo>/fr`, below `features/<YYYY-MM>/<name>/`
(`fr.artifacts.clean_layout`). It is created on demand from `origin/fr` (`ensure_worktree`),
never with a force flag, and only ever moves by fast-forward or by appending fr's own
commits.

**The feature** of a checkout is the one whose `feature.yaml` names its branch
(`fr.placement.own`): a branch that has none gets a directory at its first write.
"""

from __future__ import annotations

import fcntl
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, Final

from fr.artifacts import paths
from fr.artifacts.layout import FEATURE_FILE, tree_of
from fr.config import transition
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.artifacts.clean_layout import CleanLayout
    from fr.config.change import Opened

QUIET_BRANCH: Final = "fr"
"""The orphan branch, local and on origin, that holds a quiet repo's artifacts."""
QUIET_REF: Final = f"refs/heads/{QUIET_BRANCH}"
FETCH_REFSPEC: Final = f"+{QUIET_REF}:{paths.MEMORY_REF}"
"""The fetch of the memory branch: it moves only the remote-tracking ref."""
CONFIG_BRANCH: Final = "fr-config"
"""The configuration branch (spec 2026-11-19-event-driven-a-la-carte R1, R5): an orphan
branch beside `fr` whose tree is `.fr/`, holding the switch (`fr.config.space.CONFIG_BRANCH`)."""
CONFIG_REF: Final = f"refs/heads/{CONFIG_BRANCH}"
CONFIG_FETCH_REFSPEC: Final = f"+{CONFIG_REF}:{paths.SWITCH_REF}"
"""The fetch of the configuration branch, beside `FETCH_REFSPEC`."""

PLACEMENT_COMMIT: Final = ("-c", f"core.hooksPath={os.devnull}", "commit")
"""Only for fr-owned commits in the placement worktrees. Unlike --no-verify this also
skips prepare-commit-msg and post-commit. Signing and every other git command are unchanged."""


def placement_checkout(root: Path, branch: str) -> bool:
    """A product branch with the same name is not a placement worktree."""
    return (
        branch in (QUIET_BRANCH, CONFIG_BRANCH)
        and (root / ".git").is_file()
        and (
            root == (worktree_path(root).parent / branch).resolve()
            or (str(paths._common_dir(root)), str(root)) in _OWNED
        )
        and head_branch(root) == branch
        and read_switch(root) is not None
    )


_NETWORK_TIMEOUT_S: Final = 60
_SOURCE: Final = f"{paths.SWITCH_REF}:{paths.SWITCH_SETTINGS}"
SWITCH_SOURCE: Final = f"origin/{CONFIG_BRANCH}:{paths.SWITCH_SETTINGS}"
"""The switch as a reader types it: `_SOURCE` without `refs/remotes/`."""
_LEGACY_SOURCE: Final = f"{paths.LEGACY_SWITCH_REF}:{paths.LEGACY_SWITCH_SETTINGS}"

Network = Callable[[list[str]], "subprocess.CompletedProcess[str]"]
"""Runs one git argv against origin (bounded, never prompting)."""


@dataclass(frozen=True)
class Switch:
    """A valid quiet switch: its settings, the raw mapping they came from (for per-key
    provenance), and the commit read."""

    settings: Any  # fr.settings.model.Settings (kept loose: no import cycle at load)
    data: object
    sha: str
    ref: str = paths.SWITCH_REF
    """The remote-tracking ref the switch was read at: `SWITCH_REF`, or under R13's
    fallback `LEGACY_SWITCH_REF`."""
    source: str = _SOURCE


_CACHE: dict[tuple[str, str, str], Switch | None] = {}
"""(common dir, fr-config sha, fr sha) -> the parsed switch. The shas are read from the
filesystem on every call, so a moved ref is a new key: the cache can never serve stale
settings."""


def _git_dir(root: Path) -> Path | None:
    dot = root / ".git"
    if dot.is_dir():
        return dot
    if dot.is_file():
        try:
            line = dot.read_text().strip()
        except OSError:
            return None
        if line.startswith("gitdir:"):
            return (root / line.removeprefix("gitdir:").strip()).resolve()
    return None


_REFSTORAGE: Final = re.compile(r"(?im)^\s*refstorage\s*=\s*(\S+)")


def _reftable(common: Path) -> bool:
    """Does this repository keep its refs in a reftable (review pr1431-r3)? Then there
    are no loose refs or `packed-refs` to read, and every ref read goes through git."""
    if (common / "reftable").exists():
        return True
    try:
        config = (common / "config").read_text()
    except OSError:
        return False
    found = _REFSTORAGE.search(config)
    return found is not None and found.group(1).strip().strip('"').lower() != "files"


def _git_ref_read(cwd: Path, *args: str) -> str | None:
    """One read of a ref through git (reftable only); None when git says there is no
    such ref. A git that cannot answer refuses: an unread ref is never read as absent."""
    from fr.git import GitUnavailableError, git_answer

    try:
        done = git_answer(cwd, *args, errors="surrogateescape")
    except GitUnavailableError as e:
        raise SettingsError(f"placement: cannot read the refs of a reftable repository: {e}") from e
    if done.returncode not in (0, 1):  # 1 alone is git's "no such ref"
        raise SettingsError(
            "placement: cannot read the refs of a reftable repository: git exited "
            f"{done.returncode}: {done.stderr.strip() or 'no output'}"
        )
    return done.stdout if done.returncode == 0 else None


def _packed_lines(packed: Path) -> list[str]:
    """git's own lines of *packed*: a branch name anyone may have pushed holds other line
    separators, and bytes that are no text."""
    return packed.read_text(encoding="utf-8", errors="surrogateescape").split("\n")


def _ref_sha(common: Path, ref: str) -> str | None:
    """The sha a ref holds, read from the filesystem (loose, then packed-refs), or through
    git under reftable. None only for a ref that is not there: one the filesystem will not
    give refuses, or a repo would lose its placement (super-fr#2253)."""
    if _reftable(common):
        out = _git_ref_read(common, "rev-parse", "--verify", "--quiet", ref)
        return (out.strip() or None) if out is not None else None
    absent = (FileNotFoundError, NotADirectoryError, IsADirectoryError)
    try:
        try:
            loose = (common / ref).read_text().strip()
            if not loose:  # git never writes one: a crash left it
                raise SettingsError(f"placement: the ref {ref} is an empty file in {common}")
            return loose
        except absent:
            pass  # packed, or not there
        for line in _packed_lines(common / "packed-refs"):
            if line.startswith(("#", "^")):
                continue
            sha, _, name = line.partition(" ")
            if name == ref:
                return sha
    except absent:
        return None
    except OSError as e:
        raise SettingsError(f"placement: cannot read the ref {ref}: {e}") from e
    return None


def _has_origin(root: Path) -> bool:
    """An `origin` remote is configured. Not a git repo (or no such directory, or no git) is
    no: the caller's own repo check names that problem."""
    from fr.git import GitMissingError

    try:
        return _origin_configured(root)
    except GitMissingError:
        return False


def _origin_configured(root: Path) -> bool:
    """`_has_origin`, but a missing git raises `GitMissingError`. A git that did not answer
    refuses: exit 1 alone is git's "not configured". Read as no origin, any other failure would
    be no switch, and the repo would lose its placement (super-fr#2253)."""
    from fr.git import GitMissingError, GitUnavailableError, git_answer

    if not Path(root).is_dir():
        return False
    try:
        done = git_answer(root, "config", "--get", "remote.origin.url")
    except GitMissingError:
        raise
    except GitUnavailableError as e:
        raise SettingsError(f"placement: cannot read this repository's origin: {e}") from e
    if done.returncode not in (0, 1):
        raise SettingsError(
            "placement: cannot read this repository's origin: git config exited "
            f"{done.returncode}: {done.stderr.strip() or 'no output'}"
        )
    if done.returncode == 1:
        from fr.settings.load import _in_repo

        _in_repo(root)  # git answers 1 for a repository it cannot read too: that one refuses
    return done.returncode == 0


def switch_texts(root: Path) -> tuple[tuple[str, str] | None, tuple[str, str] | None]:
    """The raw switch files: ((sha, text) at `origin/fr-config:.fr/settings.yaml`, (sha,
    text) at `origin/fr:settings.yaml`), each None when its ref or its file is absent.
    No origin is no switch at all (R23), and with no git none can be read."""
    from fr.git import GitMissingError

    try:
        return _switch_texts(root)
    except GitMissingError:
        return None, None


def _switch_texts(root: Path) -> tuple[tuple[str, str] | None, tuple[str, str] | None]:
    """`switch_texts`, but a missing git raises, so that `_read` keeps no answer of it."""
    common = paths._common_dir(root)
    if common is None or not _origin_configured(root):
        return None, None
    from fr.settings.load import show_at_commit

    out: list[tuple[str, str] | None] = []
    for ref, rel in (
        (paths.SWITCH_REF, paths.SWITCH_SETTINGS),
        (paths.LEGACY_SWITCH_REF, paths.LEGACY_SWITCH_SETTINGS),
    ):
        sha = _ref_sha(common, ref)
        text = None if sha is None else show_at_commit(root, sha, rel)
        out.append(None if sha is None or text is None else (sha, text))
    return out[0], out[1]


def _read_legacy(root: Path) -> Switch | None:
    """The switch as an fr below S1 reads it: `origin/fr:settings.yaml` alone (R6). The
    test of the legacy copy: what `write_settings` leaves there must read the same."""
    _, old = switch_texts(Path(root))
    if old is None:
        return None
    parsed = parse_switch_text(old[1], source=_LEGACY_SOURCE)
    return (
        None if parsed is None else Switch(*parsed, old[0], paths.LEGACY_SWITCH_REF, _LEGACY_SOURCE)
    )


def _read(root: Path) -> Switch | None:
    """The switch: `origin/fr-config:.fr/settings.yaml` (R5), else the old
    `origin/fr:settings.yaml` (R13). Both there and different refuses, naming both (R6).

    Past the end of S1's transition (fr 9.2, `fr.config.transition`) the old copy is not
    read: the two are never compared, and a switch only at the old location is refused
    naming `fr migrate artifacts --yes` (spec 2026-11-28-s1-followups R4), except inside a
    mover (`transition.moving`, R3)."""
    from fr.git import GitMissingError

    common = paths._common_dir(root)
    if common is None:
        return None
    new_sha = _ref_sha(common, paths.SWITCH_REF)
    old_sha = _ref_sha(common, paths.LEGACY_SWITCH_REF)
    if new_sha is None and old_sha is None:
        return None
    refuse_old = transition.refuses_old_read()
    key = (str(common), new_sha or "", f"{old_sha or ''}{'!' if refuse_old else ''}")
    if key in _CACHE:
        return _CACHE[key]
    try:
        new, old = _switch_texts(root)
    except GitMissingError:
        return None  # never kept: git may be back for the next read
    result: Switch | None = None
    if new is not None and old is not None and new[1] != old[1]:
        _settle_differing(root, new, old)
    if new is not None:
        parsed = parse_switch_text(new[1], source=_SOURCE, branch=CONFIG_BRANCH)
        if parsed is not None:
            result = Switch(parsed[0], parsed[1], new[0], paths.SWITCH_REF, _SOURCE)
    elif old is not None:
        parsed = parse_switch_text(old[1], source=_LEGACY_SOURCE)
        if parsed is not None and refuse_old:
            raise transition.old_path_refusal(_LEGACY_SOURCE, _SOURCE)
        if parsed is not None:
            result = Switch(parsed[0], parsed[1], old[0], paths.LEGACY_SWITCH_REF, _LEGACY_SOURCE)
    _CACHE[key] = result
    return result


def unfetched_configuration(root: Path) -> SettingsError | None:
    """The refusal for a checkout whose `origin/fr` holds feature or ledger roots while
    neither switch is readable, or None. A repo made after fr 9.2 names quiet only on
    `origin/fr-config`; a checkout that did not fetch it would read as `repo` and every
    CI reader would find nothing (spec 2026-12-03-metadata-off-product-branch R24, review
    p7-r3). Only READERS (`paths.read_space`) ask: a placement move that has copied the
    artifacts but not yet switched leaves the same state, which `read_switch` must keep
    reading as `repo`. A reader cannot tell the two apart without the remote, so the
    refusal names both."""
    common = paths._common_dir(Path(root))
    if common is None:
        return None
    fr_sha = _ref_sha(common, paths.MEMORY_REF)
    if fr_sha is None or _ref_sha(common, paths.SWITCH_REF) is not None:
        return None
    if switch_texts(Path(root))[1] is not None:
        return None
    listed = _git(root, "ls-tree", "--name-only", "-z", fr_sha)
    if listed.returncode != 0:  # unread is never "holds no artifacts" (l-errors-r11)
        why = " ".join((listed.stderr or "").split()) or f"exit {listed.returncode}"
        return SettingsError(
            f"placement quiet: cannot tell whether origin/fr ({fr_sha[:12]}) holds fr's "
            f"artifacts: `git ls-tree` failed ({why}); fr will not read this repository as "
            "if its artifacts were in the product branches (R3, R24)"
        )
    names = {n for n in listed.stdout.split("\0") if n}
    if not names & set(tree_of(paths.QUIET).tops()):
        return None
    return SettingsError(
        f"placement quiet: origin/fr holds fr's artifacts but the switch that says so, "
        f"{_SOURCE}, is not here: origin/{CONFIG_BRANCH} was not fetched. Fetch it "
        f"(`git fetch origin {CONFIG_BRANCH}`) and run the command again; fr will not read "
        "this repository as if its artifacts were in the product branches (R24). (If a "
        "`fr placement move --to quiet` stopped here before it switched, run that command "
        "again: it goes on.)"
    )


_HISTORY_LIMIT: Final = 500
"""How far back fr-config's first-parent history is searched for the legacy copy's bytes."""


def history_blobs(cwd: Path, ref: str, rel: str, limit: int = _HISTORY_LIMIT) -> set[str]:
    """Every blob *rel* held on *ref*'s first-parent history (its last *limit* commits
    that touched it), read from one `git log --raw`."""
    done = _git(
        cwd, "log", "--first-parent", "--no-abbrev", "--format=", "--raw", "-n", str(limit),
        ref, "--", rel,
    )  # fmt: skip
    blobs: set[str] = set()
    for line in done.stdout.splitlines() if done.returncode == 0 else []:
        fields = line.split("\t", 1)[0].split()
        if len(fields) >= 4 and line.startswith(":"):
            blobs.update(b for b in fields[2:4] if b.strip("0"))
    return blobs


def legacy_lags(cwd: Path, ref: str, rel: str, legacy_blob: str | None) -> bool:
    """The legacy copy's bytes (*legacy_blob*) are those *rel* held at some commit on
    *ref*'s first-parent history: the configuration branch advanced through a reviewed
    change (spec 2026-11-19-event-driven-a-la-carte R6, §B "Older readers") and the old
    file has not followed yet."""
    return legacy_blob is not None and legacy_blob in history_blobs(cwd, ref, rel)


def _blob(cwd: Path, spec: str) -> str | None:
    done = _git(cwd, "rev-parse", "--verify", "--quiet", spec)
    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def settled_message(root: Path, text: str, summary: str) -> str:
    """`chore(fr): <summary>` through the commit templates of the settings *text* (the
    reviewed configuration being brought in step). `fr_message` would read the settings,
    which is the very read that is settling: it would recurse."""
    from fr.git_policy.templates import FrCommitKind, _with_trailer, render_subject
    from fr.settings.load import parse_settings_text

    # No run issue either: `run_issue` resolves the artifact space, which reads the switch.
    settings = parse_settings_text(text, source="the configuration branch", servable=False)
    kind: FrCommitKind = "bookkeeping"
    return _with_trailer(render_subject(settings, "chore", "fr", summary, None), kind)


SYNC_COMMAND: Final = "fr settings sync"
"""The operator's command that brings a lagging legacy copy in step (R6): it previews; with
`--yes` it writes. No reader writes the legacy copy on its own (review of decision
p2-config-changes-by-pr): a push straight to an unprotected configuration branch would
otherwise be copied silently, and the one signal that it moved outside review would go."""


def lag_refusal(what: str, new_at: str, old_at: str) -> SettingsError:
    """R6's refusal when the old copy holds an earlier first-parent version of the new."""
    return SettingsError(
        f"placement: {what} differ: {new_at} and {old_at}. The old one holds an earlier "
        f"version of the new one (the configuration branch moved on since), so fr will not "
        f"act until they are in step (R6). Preview the move with `{SYNC_COMMAND}` (both refs, "
        f"the tip, the commits between with their second parents), then "
        f"`{SYNC_COMMAND} --yes --expect <tip>` writes the old copy"
    )


def mismatch_refusal(what: str, new_at: str, old_at: str) -> SettingsError:
    """R6's refusal when neither file is an earlier version of the other."""
    return SettingsError(
        f"placement: {what} differ: {new_at} and {old_at}, and neither matches the other "
        "at any earlier version, so fr cannot tell which is meant (R6). Edit them by hand to "
        "the same bytes (the configuration branch through a pull request) and push them"
    )


def _settle_differing(root: Path, new: tuple[str, str], old: tuple[str, str]) -> None:
    """The two switches differ (R6): refuse, saying whether the old one lags (and naming
    `fr settings sync`) or neither matches. Never writes. Past the end of S1's transition
    the old copy is not kept, so nothing is compared (spec 2026-11-28-s1-followups R4)."""
    if not transition.keeps_old_copy():
        return
    what = "the two quiet switches"
    new_at = f"{_SOURCE} ({new[0][:12]})"
    old_at = f"{_LEGACY_SOURCE} ({old[0][:12]})"
    if legacy_lags(root, paths.SWITCH_REF, paths.SWITCH_SETTINGS, _blob(root, _LEGACY_SOURCE)):
        raise lag_refusal(what, new_at, old_at)
    raise mismatch_refusal(what, new_at, old_at)


CHANGE_REFSPEC: Final = "+refs/heads/fr-config-change/*:refs/remotes/origin/fr-config-change/*"
"""The fetch of the configuration change branches, so `changes_since` can match a merge's
second parent against their tips."""

PROPOSAL_REFSPEC: Final = (
    "+refs/heads/fr-config-proposal/*:refs/remotes/origin/fr-config-proposal/*"
)
"""The proposal branches fr pushes for the configuration app to copy (R21): the workflow
deletes each once it has opened the pull request; the change fetch takes it with `--prune`,
so a deleted proposal's tracking ref leaves the clone and a reader sees only the pending ones."""


@dataclass(frozen=True)
class SyncPlan:
    """What `fr settings sync` would do: the two refs, the configuration branch's tip and
    file blob, its first-parent commits since the old copy's version (newest first: sha,
    second-parent sha or "", subject, whether that second parent is the tip of a fetched
    `fr-config-change/*` branch), and the state. The label is information for the
    operator, never an authorization: only the operator's `--yes --expect <tip>` is.

    `absent` (lens review l-errors-r1): the configuration branch holds the switch and the
    old copy is not there at all, the state a write that stopped between the two pushes
    leaves (`fr settings init` pushed the configuration branch, then origin refused the
    old one). Its commits are the configuration branch's whole first-parent history (up
    to the history limit), and `--yes --expect <tip>` lands the old copy from that tip."""

    new_at: str
    old_at: str
    state: str  # "in-step" | "lags" | "mismatch" | "absent" | "none"
    commits: tuple[tuple[str, str, str, bool], ...] = ()
    text: str | None = None
    tip: str = ""
    blob: str = ""
    unlabelled: str = ""
    """Why the merge labels are unknown (the change branches could not be fetched, lens
    review l-errors-r8); empty when they were read."""


def changes_since(
    cwd: Path, ref: str, rel: str, blob: str
) -> tuple[tuple[str, str, str, bool], ...]:
    """The first-parent commits of *ref* after the last one where *rel* was *blob*,
    newest first: (sha, second parent, subject, merged). *merged* is true only when the
    second parent IS the tip of a fetched `refs/remotes/origin/fr-config-change/*`; the
    subject is never read for it (anyone can write a subject)."""
    listed = _git(cwd, "log", "--first-parent", "--format=%H%x09%P%x09%s",
                  "-n", str(_HISTORY_LIMIT), ref)  # fmt: skip
    if listed.returncode != 0:  # lens review l-errors-r8: never an empty list to review
        raise SettingsError(
            f"fr settings sync: cannot read the history of {ref} "
            f"({(listed.stderr or 'git log failed').strip()}); nothing was written"
        )
    changes = _git(cwd, "for-each-ref", "--format=%(objectname)",
                   "refs/remotes/origin/fr-config-change/")  # fmt: skip
    heads = set(changes.stdout.split())
    out: list[tuple[str, str, str, bool]] = []
    for line in listed.stdout.splitlines():
        sha, parents, subject = (line.split("\t", 2) + ["", ""])[:3]
        if _blob(cwd, f"{sha}:{rel}") == blob:
            break
        second = (parents.split()[1:2] or [""])[0]
        out.append((sha, second, subject, bool(second) and second in heads))
    return tuple(out)


def change_fetch_problem(fetched: subprocess.CompletedProcess[str]) -> str:
    """Why the change branches' fetch leaves the merge labels unknown, or "" (lens review
    l-errors-r8)."""
    if fetched.returncode == 0:
        return ""
    return (
        "the fr-config-change/* branches could not be fetched "
        f"({(fetched.stderr or fetched.stdout or 'git fetch failed').strip()}), so no "
        "commit is labelled"
    )


def expect_refusal(plan: SyncPlan, expect: str | None) -> SettingsError | None:
    """`--yes` writes only from the tip the operator previewed (no TOCTOU): None when
    *expect* is that tip, else the refusal naming the preview to run again."""
    if expect is not None and expect == plan.tip:
        return None
    why = (
        "`--yes` needs `--expect <tip>`, the configuration branch tip its preview showed"
        if expect is None
        else f"the configuration branch tip is now {plan.tip}, not {expect}"
    )
    return SettingsError(
        f"fr settings sync: {why}; nothing was written. Run `{SYNC_COMMAND}` to preview it "
        f"again, then `{SYNC_COMMAND} --yes --expect <tip>`"
    )


def sync_plan(root: Path) -> SyncPlan:
    """The quiet `fr settings sync` preview: fetches the two switch branches and the change
    branches, then reads (nothing is pushed)."""
    root = Path(root)
    net = _default_network(root)
    _fetch_both(root, net, None)
    fetched = net(
        ["git", "fetch", "--quiet", "--no-tags", "--prune", "origin", CHANGE_REFSPEC,
         PROPOSAL_REFSPEC]
    )  # fmt: skip
    unlabelled = change_fetch_problem(fetched)
    _CACHE.clear()
    new, old = switch_texts(root)
    new_at = f"{_SOURCE} ({new[0][:12]})" if new else f"{_SOURCE} (absent)"
    old_at = f"{_LEGACY_SOURCE} ({old[0][:12]})" if old else f"{_LEGACY_SOURCE} (absent)"
    if new is not None and old is None and parse_switch_text(new[1]) is not None:
        tip, blob = new[0], _blob(root, _SOURCE) or ""
        commits = changes_since(root, paths.SWITCH_REF, paths.SWITCH_SETTINGS, "")
        return SyncPlan(new_at, old_at, "absent", commits, new[1], tip, blob, unlabelled)
    if new is None or old is None:
        return SyncPlan(new_at, old_at, "none")
    tip, blob = new[0], _blob(root, _SOURCE) or ""
    if new[1] == old[1]:
        return SyncPlan(new_at, old_at, "in-step", tip=tip, blob=blob)
    old_blob = _blob(root, _LEGACY_SOURCE)
    if not legacy_lags(root, paths.SWITCH_REF, paths.SWITCH_SETTINGS, old_blob):
        return SyncPlan(new_at, old_at, "mismatch", tip=tip, blob=blob)
    assert old_blob is not None
    commits = changes_since(root, paths.SWITCH_REF, paths.SWITCH_SETTINGS, old_blob)
    return SyncPlan(new_at, old_at, "lags", commits, new[1], tip, blob, unlabelled)


def half_written(root: Path) -> SyncPlan | None:
    """The `absent` sync plan when origin's `fr-config` holds the quiet switch and the old
    copy on `fr` is missing (a write that stopped between its two pushes), else None.
    Fetches like the preview; writes nothing. Past the end of S1's transition there is no
    old copy to miss, so never (spec 2026-11-28-s1-followups R4)."""
    if not transition.keeps_old_copy():
        return None
    plan = sync_plan(root)
    return plan if plan.state == "absent" else None


def finish_refusal(command: str, plan: SyncPlan) -> SettingsError:
    """What a command says when it meets a half-written switch (lens review l-errors-r1):
    the sync that finishes it, previewed first."""
    return SettingsError(
        f"{command}: {plan.new_at} holds the switch but {plan.old_at} is missing: an "
        "earlier write stopped before the old copy, which an older fr reads. Finish it: "
        f"run `{SYNC_COMMAND}` to preview it, then `{SYNC_COMMAND} --yes --expect {plan.tip}`"
    )


def sync_legacy(root: Path, *, expect: str | None) -> SyncPlan:
    """`fr settings sync --yes --expect <tip>` under quiet: fetch, refuse unless the tip is
    *expect* and the old copy lags, then write it with `write_legacy`."""
    root = Path(root)
    plan = sync_plan(root)
    if plan.state == "mismatch":
        raise mismatch_refusal("the two quiet switches", plan.new_at, plan.old_at)
    if plan.state in ("lags", "absent") and plan.text is not None:
        refused = expect_refusal(plan, expect)
        if refused is not None:
            raise refused
        message = settled_message(
            root, plan.text, f"bring the old quiet switch in step with {CONFIG_BRANCH}"
        )
        write_legacy(root, plan.text, message)
        _CACHE.clear()
    return plan


def parse_switch_text(
    text: str, source: str = _SOURCE, branch: str = QUIET_BRANCH
) -> tuple[Any, object] | None:
    """A switch file's quiet settings and raw mapping, or None when it is no quiet switch:
    no live `placement` line, or `placement: repo`. One validation for every reader of a
    switch, local or through the forge (review p1-r2): a schema error, a non-canonical
    spelling or `placement: stealth` refuses (`SettingsError`), never reads as absent.

    Review pr1431-r8: a file with no live `placement` line is not a switch (an unrelated
    branch that happens to be named `fr`), so it reads as `repo`, as the hooks read it,
    and its schema is nobody's business here."""
    from fr.settings.load import parse_settings_text, yaml_of

    if not names_placement(text):
        return None
    settings = parse_settings_text(text, source=source, servable=False)
    data = yaml_of(text, source)
    problem = switch_spelling_problem(text, data, source, branch)
    if problem is not None:
        raise SettingsError(problem)
    if settings.placement == paths.QUIET:
        return settings, data
    if settings.placement != paths.REPO:
        raise SettingsError(
            f"{source}: placement: {settings.placement} cannot be set on the `{branch}` "
            "switch: stealth is chosen per run, never by repo settings (R24); the switch "
            "says `placement: quiet`"
        )
    return None


_CANONICAL_PLACEMENT: Final = re.compile(r"placement: [a-z]+")


def _live_placement_lines(text: str) -> list[str]:
    return [
        line
        for line in text.splitlines()
        if "placement" in line and not line.lstrip().startswith("#")
    ]


def names_placement(text: str) -> bool:
    """Does a root `settings.yaml` on `fr` have a live line naming `placement`? Only
    such a file is a switch, quiet or repo (review pr1431-r8); the hooks ask the same."""
    return bool(_live_placement_lines(text))


def fr_branch_problem(root: Path) -> str | None:
    """Why `origin/fr` (as last fetched) is not fr's own branch, or None (spec
    2026-12-03-metadata-off-product-branch R15): fr's branch is an orphan beside the
    product whose top-level names lie within `features`, `ledger`, `epics`, `README.md` and
    `settings.yaml`,
    and a root `settings.yaml` there names a placement (the single-commit switch branch of
    before 9.2). None when `origin/fr` is absent: there is nothing to refuse."""
    from fr.settings.load import show_at_commit

    common = paths._common_dir(Path(root))
    sha = _ref_sha(common, paths.MEMORY_REF) if common is not None else None
    if sha is None:
        return None
    listed = _git(root, "ls-tree", "--name-only", "-z", sha)
    if listed.returncode != 0:
        return f"its tree cannot be read ({listed.stderr.strip()})"
    allowed = {
        *tree_of(paths.QUIET).tops(epics=True),  # with the shared epic root (2026-12-09 R2)
        paths.LEDGER_DIR,  # of a branch not converted yet
        paths.README_FILE,  # the placement branch's README (R15)
        paths.LEGACY_SWITCH_SETTINGS,
    }
    names = [n for n in listed.stdout.split("\0") if n]
    if bad := sorted(n for n in names if n not in allowed):
        return f"its root holds {bad[0]!r}, which fr's branch never does"
    if paths.LEGACY_SWITCH_SETTINGS in names:
        text = show_at_commit(Path(root), sha, paths.LEGACY_SWITCH_SETTINGS)
        if text is None or not names_placement(text):
            return f"its root {paths.LEGACY_SWITCH_SETTINGS} names no placement"
    others = product_refs(root)
    if others:
        total = _git(root, "rev-list", "--count", sha).stdout.strip()
        own = _git(root, "rev-list", "--count", sha, "--not", *others).stdout.strip()
        if total != own:
            return "it shares history with the product's branches, where it must be an orphan"
    return None


def switch_spelling_problem(
    text: str, data: object, source: str = _SOURCE, branch: str = QUIET_BRANCH
) -> str | None:
    """Why the switch's `placement` is not spelled canonically, or None (review p6-r3).

    The hooks and the OpenCode plugin read the switch WITHOUT `fr` (R26), so they and fr
    must agree on what a valid switch is: one line `placement: <value>`, at column 0,
    unquoted, with no comment and no trailing space, and no other live line naming
    `placement`. Every other spelling YAML accepts (quoted, commented, flow, indented,
    a quoted or escaped key) is refused here, and the hooks treat it as fr-enabled, so
    neither side reads it as `repo`. `fr settings init --quiet` writes the canonical
    line. A file naming no placement at all is fine (the default, `repo`)."""
    live = _live_placement_lines(text)
    if len(live) == 1 and _CANONICAL_PLACEMENT.fullmatch(live[0]):
        return None
    if not live and not (isinstance(data, dict) and "placement" in data):
        return None
    found = "; ".join(repr(line) for line in live) or "a key that does not read `placement`"
    return (
        f"{source}: the placement must be spelled exactly `placement: quiet` (or "
        "`placement: repo`): one line, at column 0, unquoted, with no comment, and no other "
        "line naming placement, because the hooks read the switch without fr (R26); found "
        f"{found}. Rewrite it and push `{branch}`"
    )


def read_switch(root: Path) -> Any:
    """The quiet settings the switch carries (`fr.settings.model.Settings`), or None
    when there is no switch: no origin, no `origin/fr-config:.fr/settings.yaml`, or one
    saying `placement: repo`. The old `origin/fr:settings.yaml` is read only before fr 9.2.
    A file that is there but unreadable or invalid refuses (`SettingsError`, R2): it is
    never read as absent."""
    switch = _read(Path(root))
    return None if switch is None else switch.settings


def switch(root: Path) -> Switch | None:
    """`read_switch` with the raw mapping and the commit, for the settings loader."""
    return _read(Path(root))


def worktree_path(root: Path) -> Path:
    """`~/.cache/fr/worktrees/<repo>/fr`, beside isolation's own worktrees (same `<repo>`
    as `fr.isolation.types.repo_cache_name`, read without a subprocess). A relative *root*
    (`.`) is resolved first: its name would otherwise be empty."""
    root = Path(root).resolve()
    common = paths._common_dir(root)
    name = common.parent.name if common is not None and common.name == ".git" else root.name
    home = Path(os.environ.get("HOME", str(Path.home())))
    return home / ".cache" / "fr" / "worktrees" / name / QUIET_BRANCH


def head_branch(root: Path) -> str | None:
    """The branch checked out at *root*, from its HEAD file; None when detached."""
    git_dir = _git_dir(Path(root))
    if git_dir is None:
        return None
    common = paths._common_dir(Path(root))
    if common is not None and _reftable(common):
        out = (_git_ref_read(Path(root), "symbolic-ref", "--quiet", "HEAD") or "").strip()
        return out.removeprefix("refs/heads/") if out.startswith("refs/heads/") else None
    try:
        head = (git_dir / "HEAD").read_text().strip()
    except OSError:
        return None
    return head.removeprefix("ref: refs/heads/") if head.startswith("ref: refs/heads/") else None


def _branch_names(common: Path) -> set[str]:
    """Every local and `origin` branch name, from the filesystem."""
    prefixes = ("refs/heads/", "refs/remotes/origin/")
    names: set[str] = set()
    if _reftable(common):
        out = _git_ref_read(common, "for-each-ref", "--format=%(refname)", *prefixes) or ""
        for name in out.split("\n"):
            for prefix in prefixes:
                if name.startswith(prefix):
                    names.add(name.removeprefix(prefix))
        names.discard("HEAD")
        names.difference_update((QUIET_BRANCH, CONFIG_BRANCH))
        return names
    for prefix in prefixes:
        base = common / prefix
        if base.is_dir():
            names.update(p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file())
    packed = common / "packed-refs"
    try:
        lines = _packed_lines(packed) if packed.is_file() else []
    except OSError:
        lines = []
    for line in lines:
        name = line.partition(" ")[2]
        for prefix in prefixes:
            if name.startswith(prefix):
                names.add(name.removeprefix(prefix))
    names.discard("HEAD")
    names.difference_update((QUIET_BRANCH, CONFIG_BRANCH))
    return names


def _where(placement: str) -> tuple[str, str]:
    """(refusal prefix, where a feature path lives) for the shared quiet/stealth checks."""
    if placement == "stealth":
        return "placement stealth", "the tracking repo's directory for this target"
    return "placement quiet", f"the `{QUIET_BRANCH}` branch"


def check_branch(branch: str) -> None:
    """Refuse a feature branch named like one of fr's own."""
    if branch in (QUIET_BRANCH, CONFIG_BRANCH):
        raise SettingsError(
            f"placement quiet: a feature branch cannot be named `{branch}`, the branch "
            "that holds the " + ("artifacts" if branch == QUIET_BRANCH else "configuration")
        )
    paths.checked_feature_id(branch)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    from fr.git import GitUnavailableError, git_answer

    try:
        return git_answer(root, *args)
    except GitUnavailableError as e:
        raise SettingsError(f"placement quiet: {e}") from e


_OWNED: set[tuple[str, str]] = set()
"""(common dir, worktree path) pairs already verified this process."""


def _check_owner(root: Path, path: Path, branch: str = QUIET_BRANCH) -> None:
    """The worktree at *path* must be THIS repo's (`check_repo`), on `fr`."""
    mine = paths._common_dir(Path(root))
    if mine is not None and (str(mine), str(path)) in _OWNED and head_branch(path) == branch:
        return
    check_repo(root, path, branch)
    head = _git(path, "symbolic-ref", "--quiet", "HEAD")
    if head.returncode != 0 or head.stdout.strip() != f"refs/heads/{branch}":
        raise SettingsError(
            f"placement quiet: {path} is a worktree of {Path(root).resolve()} but its HEAD is "
            f"{head.stdout.strip() or 'detached'}, not refs/heads/{branch}; fr writes there "
            f"only on `{branch}`. Switch it back (`git -C {path} switch {branch}`)"
        )
    _OWNED.add((str(mine), str(path)))


def check_repo(root: Path, path: Path, branch: str = QUIET_BRANCH) -> None:
    """The worktree at *path* must be THIS repo's, whatever it has checked out. The path is
    keyed by the repo's directory name only, so two repos of the same name share it: reusing
    another repo's worktree would commit this repo's artifacts to that repo's `fr` branch and
    push them to its origin."""
    mine = paths._common_dir(Path(root))
    theirs = _git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    owner = Path(theirs.stdout.strip()).resolve() if theirs.returncode == 0 else None
    if mine is None or owner is None or owner != mine.resolve():
        owner_repo = owner.parent if owner is not None and owner.name == ".git" else owner
        raise SettingsError(
            f"placement quiet: {path} is the `{branch}` worktree of another repository "
            f"({owner_repo or 'unknown'}), not of {Path(root).resolve()}: two repos with the "
            "same directory name share that path. Move one of them (or that worktree) "
            "away and retry"
        )


def _refuse_unrelated_local(
    root: Path, branch: str = QUIET_BRANCH, tracking: str = paths.MEMORY_REF
) -> None:
    """A local `fr` (or `fr-config`) branch is adopted only when it is an ancestor or a
    descendant of its `origin/` ref (review p3-r9): any other one is somebody else's
    history, and committing on it would push a second, unrelated root to origin."""
    remote = _git(root, "rev-parse", "--verify", "--quiet", f"{tracking}^{{commit}}")
    if remote.returncode != 0:
        return
    local = f"refs/heads/{branch}"
    for older, newer in ((local, tracking), (tracking, local)):
        if _git(root, "merge-base", "--is-ancestor", older, newer).returncode == 0:
            return
    raise SettingsError(
        f"placement quiet: the local `{branch}` branch is neither an ancestor nor a "
        f"descendant of origin/{branch}, so it is not this repo's history there; "
        f"fr will not adopt it. Rename or delete it (`git branch -m {branch} "
        f"{branch}-old`) and retry"
    )


def config_tree_problem(names: list[str], depth: int) -> str | None:
    """The first path of a configuration branch's tree outside `.fr/` (*depth* 0, quiet's
    `fr-config`) or outside `<one segment>/.fr/` (*depth* 1, a stealth `<branch>-config`),
    or None. Spec 2026-11-19-event-driven-a-la-carte §B: the tree is `.fr/`. The hooks'
    `_fr_config_tree_ok` and marker.ts `configTreeOk` are the same rule."""
    from fr.config.space import SPACE_DIR

    top = f"{SPACE_DIR}/"
    below = f"/{SPACE_DIR}/"
    for name in names:
        if not name:
            continue
        if depth == 0:
            if not (name.startswith(top) and len(name) > len(top)):
                return name
            continue
        at = name.find(below)
        if at <= 0 or "/" in name[:at] or len(name) <= at + len(below):
            return name
    return None


def refuse_foreign_config(
    cwd: Path, ref: str, *, branch: str, depth: int, product_refs: list[str]
) -> None:
    """Refuse to adopt (or push) *ref* as the configuration branch *branch* unless it is
    one (review p2-r2): its tree lies below `.fr/` (`config_tree_problem`) and none of its
    commits is reachable from *product_refs* (an orphan beside the product, never a branch
    cut from it). Mirrors `fr.placement.move._refuse_foreign_fr_branch`."""
    sha = _git(cwd, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").stdout.strip()
    if not sha:
        return
    from fr.config.space import SPACE_DIR

    where = f"{SPACE_DIR}/" if depth == 0 else f"<target-dir>/{SPACE_DIR}/"
    listed = _git(cwd, "ls-tree", "-r", "-z", "--name-only", sha)
    if listed.returncode != 0:
        raise SettingsError(
            f"placement: cannot read the tree of `{branch}` ({sha[:12]}): "
            f"{listed.stderr.strip()}; fr will not adopt a branch it cannot inspect"
        )
    bad = config_tree_problem(listed.stdout.split("\0"), depth)
    if bad is not None:
        raise SettingsError(
            f"placement: `{branch}` ({sha[:12]}) is not a configuration branch: its tree "
            f"holds {bad!r}, outside {where} (spec 2026-11-19-event-driven-a-la-carte §B: an "
            f"orphan branch whose tree is {where}). fr will not adopt or push it; rename or "
            "remove that branch and retry"
        )
    others = [r for r in product_refs if r]
    if not others:
        return
    total = _git(cwd, "rev-list", "--count", sha).stdout.strip()
    own = _git(cwd, "rev-list", "--count", sha, "--not", *others).stdout.strip()
    if total != own:
        raise SettingsError(
            f"placement: `{branch}` ({sha[:12]}) is not a configuration branch: it shares "
            "history with the product's branches, where it must be an orphan (spec "
            "2026-11-19-event-driven-a-la-carte §B). fr will not adopt or push it; rename "
            "or remove that branch and retry"
        )


_OWN_REFS: Final = (
    QUIET_REF,
    CONFIG_REF,
    paths.MEMORY_REF,
    paths.SWITCH_REF,
    "refs/remotes/origin/HEAD",
)


def product_refs(root: Path) -> list[str]:
    """Every local and origin branch of *root* that is the product's: all but quiet's own
    (`fr`, `fr-config`), the configuration change branches and the proposals the app copies
    (a push leaves a tracking ref of each)."""
    listed = _git(root, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes/origin")
    return [
        r
        for r in listed.stdout.split("\n")
        if r
        and r not in _OWN_REFS
        and "/fr-config-change/" not in r
        and "/fr-config-proposal/" not in r
    ]


def _check_config_refs(root: Path) -> None:
    """`origin/fr-config` and a local `fr-config`, each when present, are configuration
    branches (`refuse_foreign_config`)."""
    others = product_refs(root)
    for ref in (paths.SWITCH_REF, CONFIG_REF):
        refuse_foreign_config(root, ref, branch=CONFIG_BRANCH, depth=0, product_refs=others)


def _release_unreachable_holder(root: Path, path: Path, branch: str) -> None:
    """Free *branch* from a registration whose path this host does not have, when that is
    fr's own quiet worktree as a container's `$HOME` names it (gh#1992): git lets one
    worktree hold a branch, so the host could never make its own. Never a path fr would not
    have chosen (`.../.cache/fr/worktrees/<repo>/<branch>`, this repo's name)."""
    from fr.isolation.registrations import release_absent_holder

    release_absent_holder(
        root,
        path,
        branch,
        because="a container made it at its own home directory",
        ours=lambda held: held.parts[-5:] == path.parts[-5:],
    )


def ensure_worktree(root: Path) -> Path:
    """The fr worktree, created on demand from `origin/fr` (a local `fr` branch tracking
    it), never with a force flag. Refuses a path that is there but is not it."""
    return _ensure_linked(root, worktree_path(root), QUIET_BRANCH, paths.MEMORY_REF)


def config_worktree_path(root: Path) -> Path:
    """`~/.cache/fr/worktrees/<repo>/fr-config`, beside the `fr` worktree
    (`fr.config.space.quiet_checkout` answers the same path); in a container that acts for
    a feature, beside the `fr` worktree it recorded (gh#2001)."""
    from fr.placement.recorded import recorded_config

    return recorded_config(root) or worktree_path(root).parent / CONFIG_BRANCH


def ensure_config_worktree(root: Path) -> Path | None:
    """The `fr-config` worktree (R5), created on demand from `origin/fr-config` like the
    `fr` one; None while neither that ref nor a local `fr-config` exists."""
    common = paths._common_dir(Path(root))
    if common is None:
        return None
    if _ref_sha(common, paths.SWITCH_REF) is None and _ref_sha(common, CONFIG_REF) is None:
        return None
    _check_config_refs(root)
    from fr.placement.recorded import missing_config, recorded_config

    mounted = recorded_config(root)
    if mounted is not None and not (mounted / ".git").exists():
        raise missing_config(mounted)
    path = _ensure_linked(root, config_worktree_path(root), CONFIG_BRANCH, paths.SWITCH_REF)
    _fast_forward_linked(root, path, CONFIG_BRANCH, paths.SWITCH_REF)
    return path


def require_current_config_worktree(root: Path) -> Path | None:
    """The `fr-config` worktree, fast-forwarded to `origin/fr-config` and refused unless it
    then IS that tip with no uncommitted or untracked file (review p4-r7). Readers read this
    worktree, so a migration that moves a file into the configuration space refuses here,
    before any product file leaves, rather than skip a fast-forward silently. None while
    there is no `fr-config` (nothing to check)."""
    path = ensure_config_worktree(root)
    if path is None:
        return None
    status = _git(path, "status", "--porcelain", "--untracked-files=all")
    if status.returncode:
        raise SettingsError(f"cannot read git status in {path}: {status.stderr.strip()}")
    dirty = status.stdout.splitlines()
    if dirty:
        raise SettingsError(
            f"placement quiet: the `{CONFIG_BRANCH}` worktree {path} has uncommitted changes "
            f"({len(dirty)} path(s), e.g. {dirty[0].strip()}): fr reads that worktree, so it "
            f"will not move configuration into it. Propose them as a pull request to "
            f"`{CONFIG_BRANCH}`, or set them aside (`git -C {path} stash -u`), then run "
            "`fr migrate artifacts --yes` again (S1 R10)"
        )
    head = _git(path, "rev-parse", "--verify", "--quiet", "HEAD").stdout.strip()
    tip = _git(path, "rev-parse", "--verify", "--quiet", paths.SWITCH_REF).stdout.strip()
    if head != tip:
        raise SettingsError(
            f"placement quiet: the `{CONFIG_BRANCH}` worktree {path} has diverged from "
            f"{paths.SWITCH_REF} (HEAD {head[:12] or 'none'}, tip {tip[:12] or 'none'}): its "
            f"commits are not on origin, and fr will not move configuration into it. Propose "
            f"them as a pull request to `{CONFIG_BRANCH}`, or drop them "
            f"(`git -C {path} reset --keep {paths.SWITCH_REF}`), then run "
            "`fr migrate artifacts --yes` again (S1 R10)"
        )
    return path


def _ensure_linked(root: Path, path: Path, branch: str, tracking: str) -> Path:
    """A linked worktree of *root* at *path* on *branch*, created from *tracking* (or the
    local branch), never with a force flag. Refuses a path that is there but is not it."""
    if (path / ".git").exists():
        _check_owner(root, path, branch)
        return path
    if path.exists() and any(path.iterdir()):
        raise SettingsError(
            f"placement quiet: {path} exists and is not the `{branch}` worktree; "
            "move it away and retry"
        )
    from fr.isolation.registrations import forget_stale_entry

    path.parent.mkdir(parents=True, exist_ok=True)
    forget_stale_entry(root, path)
    _release_unreachable_holder(root, path, branch)
    local = _git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}^{{commit}}")
    if local.returncode == 0:
        _refuse_unrelated_local(root, branch, tracking)
        argv = ["worktree", "add", str(path), branch]
    else:
        argv = ["worktree", "add", "--no-track", "-b", branch, str(path), tracking]
    done = _git(root, *argv)
    if done.returncode != 0 and not (path / ".git").exists():
        raise SettingsError(
            f"placement quiet: cannot create the `{branch}` worktree at {path}: "
            f"{done.stderr.strip()}"
        )
    if local.returncode != 0:
        _git(root, "config", f"branch.{branch}.remote", "origin")
        _git(root, "config", f"branch.{branch}.merge", f"refs/heads/{branch}")
    else:  # the local branch may be behind what was fetched before there was a worktree
        _fast_forward_linked(root, path, branch, tracking)
    return path


def preview_problem(root: Path) -> str | None:
    """Why a read-only preview (`fr archive --dry-run`, review p3-r5) cannot see what a
    real run at *root* would read, or None when it can: the real run creates the `fr`
    worktree from `origin/fr` on demand, and a preview creates nothing."""
    path = worktree_path(root)
    if not (path / ".git").exists():
        return (
            f"there is no `{QUIET_BRANCH}` worktree yet at {path} (the real run creates it "
            f"from origin/{QUIET_BRANCH} before it reads)"
        )
    return None


def sync_adoption_copy() -> None:
    """Bring adoption's own clean, linked memory checkout forward, never replay or reset."""
    root = Path.cwd()
    path = worktree_path(root)
    _check_owner(root, path)
    with fr_worktree_lock(path):
        status = _git(path, "status", "--porcelain", "--untracked-files=all")
        if status.returncode or status.stdout or fr_worktree_problem(path, dirty=False):
            raise SettingsError("the adoption memory checkout is not clean")
        fast_forward(root)


def fast_forward(root: Path) -> None:
    """Move the fr worktree up to `origin/fr` when it is strictly behind (never a reset:
    a local `fr` that diverged keeps its commits, and `fr push` replays them)."""
    _fast_forward_linked(root, worktree_path(root), QUIET_BRANCH, paths.MEMORY_REF)


def _fast_forward_linked(root: Path, path: Path, branch: str, tracking: str) -> None:
    if not (path / ".git").exists():
        return
    _check_owner(root, path, branch)
    fetched = _git(path, "rev-parse", "--verify", "--quiet", tracking)
    if fetched.returncode != 0 or fetched.stdout == _git(path, "rev-parse", "HEAD").stdout:
        return
    tip = fetched.stdout.strip()
    behind = _git(path, "merge-base", "--is-ancestor", "HEAD", tip)
    if behind.returncode == 0:
        with quiet_writer(path) if branch == QUIET_BRANCH else nullcontext():
            done = _git(path, "merge", "--ff-only", "--quiet", tip)
        if done.returncode != 0:  # lens review l-errors-r10: never left behind silently
            why = (done.stderr or done.stdout or "git merge failed").strip().splitlines()
            print(
                f"fr: the `{branch}` worktree {path} could not fast-forward to {tracking} "
                f"({why[0] if why else 'git merge failed'}), so fr reads it as it was. Set "
                f"the local changes aside (`git -C {path} stash -u`) and run the command "
                "again",
                file=sys.stderr,
            )


def behind(fr_root: Path) -> bool:
    """Whether `origin/fr`, as last fetched, has commits that the fr worktree does not."""
    if _git(fr_root, "rev-parse", "--verify", "--quiet", paths.MEMORY_REF).returncode != 0:
        return False
    return _git(fr_root, "merge-base", "--is-ancestor", paths.MEMORY_REF, "HEAD").returncode != 0


def owner_of(fr_root: Path, fid: str) -> str | None:
    """The branch that the feature *fid* names as its own, or None when it names none.

    It is input from whoever can push to the `fr` branch, and it is printed into
    suggested commands (`fr archive --branch <owner>`): text that is no safe branch name
    (`paths.unsafe_branch`: a space, a newline or another control character, a leading
    `-`...) is ignored, with a notice that names the file but never echoes the text
    (lens l-security-r2)."""
    from fr.artifacts.clean_layout import clean_over

    try:
        text = clean_over(fr_root, paths.QUIET).bookkeeping(fid).branch_text
    except SettingsError:
        return None
    owner = (text or "").strip()
    if not owner:
        return None
    why = paths.unsafe_branch(owner)
    if why is not None:
        print(
            f"fr: ignoring the branch in {fid}'s `{FEATURE_FILE}`: it is no safe branch name "
            f"({why})",
            file=sys.stderr,
        )
        return None
    return owner


def branch_of(root: Path) -> str | None:
    """The branch a checkout works on: its HEAD, or the marker's branch when detached."""
    branch = head_branch(root)
    if branch is None:
        from fr.isolation.marker import marker_at

        marker = marker_at(root)
        recorded = marker.get("branch") if marker else None
        branch = recorded if isinstance(recorded, str) else None
    return branch


ACTS_FOR_BRANCH: Final = re.compile(r"chore/(?:ops|archive)-([A-Za-z0-9._-]+)")
"""The workspace branches that may act for a feature (R13): the DevOps stage's ops
workspace `chore/ops-<slug>` and the tester walker's `chore/archive-<slug>`."""


def run_plan_slugs(layout: CleanLayout, feature: str, branch: str) -> tuple[set[str], list[str]]:
    """Every name of the plans that the runs of *branch* in *feature* emitted (R13): a plan's id,
    its own name in the feature, and the one it had in the old layout; for a planless debug run
    its own id, which names its DevOps workspace (`fr.ops.gate.GateTarget.slug`). With them,
    each cursor that could not be read and why (lens l-errors-r3: named in the refusal, never
    read as "no plan")."""
    from fr.run.followup import is_planless
    from fr.run.model import RunStateError, parse_run_state

    slugs: set[str] = set()
    unreadable: list[str] = []
    for path in layout.held("run", feature=feature).values():
        try:
            state = parse_run_state(path.read_text())
        except (RunStateError, OSError, ValueError) as exc:
            first = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
            unreadable.append(f"{path} ({first})")
            continue
        if state.branch != branch:
            continue
        if is_planless(state):
            slugs.add(state.run)
        for record in state.steps.values():
            plan = (record.emitted or {}).get("plan")
            if not isinstance(plan, str) or not plan.strip("/"):
                continue
            try:
                there = layout.emitted(plan, feature=feature)
            except SettingsError as exc:
                unreadable.append(f"{path} ({exc})")
                continue
            found = layout.id_of(there)
            if found is not None and found[0] == "plan":
                slugs |= {there.name, *layout.known_as(*found)}
    return slugs, unreadable


def acts_for_problem(
    placement: str | None,
    workspace_branch: str | None,
    acted: str,
    layout: Callable[[], CleanLayout],
) -> str | None:
    """Why a workspace on *workspace_branch* may not act for *acted* (R13), or None when all
    three conditions hold: placement quiet or stealth, a `chore/ops-<slug>` or
    `chore/archive-<slug>` workspace whose `<slug>` names the plan of a run of *acted* that
    the feature holds, and a feature in *layout* that is *acted*'s."""
    if placement not in (paths.QUIET, paths.STEALTH):
        return f"the placement is {placement or 'repo'}, not quiet or stealth"
    match = ACTS_FOR_BRANCH.fullmatch(workspace_branch or "")
    if match is None:
        return (
            f"the workspace branch {workspace_branch!r} is neither chore/ops-<slug> nor "
            "chore/archive-<slug>"
        )
    try:
        held = layout()
        fid = held.feature_of_branch(acted)
    except SettingsError as e:
        return str(e)
    if fid is None:
        return f"no feature's `{FEATURE_FILE}` names the branch {acted!r}"
    slugs, unreadable = run_plan_slugs(held, fid, acted)
    if match.group(1) not in slugs:
        named = ", ".join(sorted(slugs)) or "none"
        bad = f"; these cursors cannot be read: {'; '.join(unreadable)}" if unreadable else ""
        return (
            f"{match.group(1)!r} is not the plan slug of a run of {acted!r} in "
            f"{fid} (its runs' plan slugs: {named}{bad})"
        )
    return None


def acts_for_holds(
    root: Path, marker: Mapping[str, Any] | None, placement: str, space_root: Path
) -> str | None:
    """The branch the workspace at *root* acts for, None when its marker names none; a
    `SettingsError` when the marker's `acts_for` fails R13's conditions (never a fallback
    to the workspace's own feature)."""
    if not marker or marker.get("acts_for") is None:
        return None
    acted = marker["acts_for"]
    if not isinstance(acted, str):
        raise SettingsError(
            f"{Path(root) / '.fr-isolation'}: `acts_for` is not a branch name ({acted!r}); "
            "fr will not fall back to this workspace's own feature"
        )
    from fr.placement.own import layout_at_root

    problem = acts_for_problem(
        placement, branch_of(root), acted, lambda: layout_at_root(placement, space_root, root)
    )
    if problem is not None:
        raise SettingsError(
            f"placement {placement}: the workspace {root} acts for {acted!r}, but {problem}; "
            "fr will not fall back to this workspace's own feature (R13)"
        )
    return acted


def quiet_space(root: Path, *, create: bool = True) -> paths.ArtifactSpace:
    """The quiet `ArtifactSpace` of the checkout at *root*: the fr worktree, and the
    feature its branch names (none in the fr worktree itself). `create=False` (`fr
    settings paths --no-create`, the hooks' read, review p6-r4) computes the space
    without creating the local `fr` branch or the fr worktree."""
    root = Path(root)
    path = worktree_path(root)
    branch = branch_of(root)
    if branch == QUIET_BRANCH or root.resolve() == path.resolve():
        return paths.ArtifactSpace(paths.QUIET, path, None)
    if branch is None:
        raise SettingsError(
            f"placement quiet: {root} has a detached HEAD and no workspace marker naming "
            "its branch; a quiet feature is named by its branch"
        )
    from fr.isolation.marker import marker_at
    from fr.placement.recorded import check_quiet, recorded_checkout

    marker = marker_at(root)
    recorded = recorded_checkout(root, marker, path)  # R13a: a devcontainer reads its mount
    if recorded is not None:
        check_quiet(root, recorded)
        path = recorded
        # The recursive commit runs from this verified host mount, not the workspace
        # carrying the marker. In a devcontainer $HOME cannot reconstruct its path.
        _check_owner(root, path)
    check_branch(branch)
    if create and recorded is None:  # never a worktree created at a recorded path
        ensure_worktree(root)
    from fr.placement.own import clean_space

    return clean_space(paths.QUIET, path, root, branch, marker, create=create)


LOCK_NAME: Final = "fr-worktree.lock"
"""The fr worktree's lock, in ITS git dir: every workspace of a repo shares one fr
worktree and one index there, so its commits, replays and pushes are serialised."""
LOCK_WAIT_SECONDS: float = 10.0
_LOCK_POLL_S: Final = 0.05


def _fr_git_dir(fr_root: Path) -> Path:
    done = _git(fr_root, "rev-parse", "--absolute-git-dir")
    if done.returncode != 0 or not done.stdout.strip():
        raise SettingsError(
            f"placement quiet: git cannot name the git dir of the `{QUIET_BRANCH}` worktree "
            f"at {fr_root}: {done.stderr.strip()}"
        )
    return Path(done.stdout.strip())


_RUN_LOCK: ContextVar[tuple[int, Path] | None] = ContextVar("fr_run_lock", default=None)
_WRITER: ContextVar[tuple[int, Path] | None] = ContextVar("fr_quiet_writer", default=None)


@contextmanager
def run_lock(root: Path, *, writing: bool = False) -> Iterator[None]:
    """Take the same lock as commit/replay, before even reading the attempt.

    An ordinary writer without a receipt to reconcile requests the writer
    guard up front. Only this transaction's inner commit may borrow the lock.
    A fork with the same context variables takes its own lock.
    """
    checkout = paths.space_for(root).checkout
    # Recovery needs the lock even while an earlier boundary is pending. Writes
    # inside the transaction must still pass the ordinary writer check below.
    with _exclusive(checkout) as git_dir:
        token = _RUN_LOCK.set((os.getpid(), git_dir))
        try:
            with fr_worktree_lock(checkout) if writing else nullcontext():
                yield
        finally:
            _RUN_LOCK.reset(token)


@contextmanager
def _exclusive(fr_root: Path) -> Iterator[Path]:
    """Hold the worktree lock, including across a run's receipt reconciliation."""
    git_dir = _fr_git_dir(fr_root)
    with _locked(git_dir, LOCK_WAIT_SECONDS) as held:
        if not held:
            raise SettingsError(
                f"placement quiet: another fr command holds {git_dir / LOCK_NAME} (it is "
                f"committing or pushing on the shared `{QUIET_BRANCH}` worktree); retry when it "
                "is done"
            )
        yield git_dir


@contextmanager
def worktree_held(fr_root: Path, *, wait: bool) -> Iterator[bool]:
    """Whether this block holds the worktree lock: tried once, or with *wait* for as long as a
    writer waits. For a command that can do without it (an epic write, spec
    2026-12-batch-epic-write-isolation) and appends nothing to the branch, so an unpublished
    boundary at the tip (`fr_worktree_lock`) is no reason to refuse it."""
    with _locked(_fr_git_dir(fr_root), LOCK_WAIT_SECONDS if wait else 0.0) as held:
        yield held


@contextmanager
def _locked(git_dir: Path, seconds: float) -> Iterator[bool]:
    """Whether the lock in *git_dir* was free within *seconds*, and is held in this block."""
    if _RUN_LOCK.get() == (os.getpid(), git_dir):
        yield True
        return
    with (git_dir / LOCK_NAME).open("a") as handle:
        deadline = time.monotonic() + seconds
        while not (held := _try_lock(handle)) and time.monotonic() < deadline:
            time.sleep(_LOCK_POLL_S)
        try:
            yield held
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _try_lock(handle: IO[str]) -> bool:
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


@contextmanager
def fr_worktree_lock(fr_root: Path) -> Iterator[None]:
    """Serialize shared writers and reserve an unpublished tip for its owner.

    Check *before* any record callback, including those that bypass commit_paths.
    The owner's atomic push checks the exact receipt and pair after vetting and
    after every replay. It may send the tip but never append to it.
    """
    with _exclusive(fr_root):
        if not (fr_root / ".git").is_file() or head_branch(fr_root) != QUIET_BRANCH:
            yield
            return
        from fr.git_policy.boundaries import SENDING, protect
        from fr.git_policy.push import PushRefusedError

        if SENDING.get() is None:
            try:
                protect(fr_root, paths.MEMORY_REF, "HEAD", code=False)
            except (PushRefusedError, OSError, UnicodeError) as e:
                raise SettingsError(f"placement quiet: {e}") from e
        token = _WRITER.set((os.getpid(), fr_root.resolve()))
        try:
            yield
        finally:
            _WRITER.reset(token)


@contextmanager
def quiet_writer(fr_root: Path) -> Iterator[None]:
    """A direct commit or fast-forward may be inside an already guarded writer."""
    from fr.git_policy.boundaries import SENDING

    if SENDING.get() is not None:
        raise SettingsError("cannot append to a pending boundary during publication")
    if _WRITER.get() == (os.getpid(), fr_root.resolve()):
        yield
    else:
        with fr_worktree_lock(fr_root):
            yield


def fr_worktree_problem(fr_root: Path, *, dirty: bool = True) -> str | None:
    """Why fr cannot commit or replay on the fr worktree right now, or None: a rebase or
    merge someone left in progress there, or (with *dirty*, for who needs every file as committed)
    uncommitted changes to tracked files. A pathspec commit is not blocked by unrelated edits,
    and a replay (`fr.git_policy.vouch.move`) only by an edit of a file it changes."""
    git_dir = _fr_git_dir(fr_root)
    for name, what in (
        ("rebase-merge", "a rebase in progress"),
        ("rebase-apply", "a rebase in progress"),
        ("MERGE_HEAD", "a merge in progress"),
        ("CHERRY_PICK_HEAD", "a cherry-pick in progress"),
    ):
        if (git_dir / name).exists():
            return (
                f"the `{QUIET_BRANCH}` worktree at {fr_root} has {what}; finish or abort it "
                f"there (`git -C {fr_root} rebase --abort`) and retry"
            )
    if not dirty:
        return None
    status = _git(fr_root, "status", "--porcelain", "--untracked-files=no")
    if status.returncode:
        return f"cannot read git status in {fr_root}: {status.stderr.strip()}"
    if status.stdout.strip():
        first = status.stdout.strip().splitlines()[0][3:]
        return (
            f"the `{QUIET_BRANCH}` worktree at {fr_root} has uncommitted changes to tracked "
            f"files ({first}); commit or discard them there and retry"
        )
    return None


def _default_network(root: Path) -> Network:
    """Runs one git argv that talks to origin. Its stderr comes back without credentials: every
    refusal here prints it, and a remote's reply may repeat one."""

    def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
        from fr.debt.render import redact
        from fr.git import git_env

        env = git_env({"GIT_TERMINAL_PROMPT": "0"})
        try:
            done = subprocess.run(
                argv,
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                timeout=_NETWORK_TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(argv, 124, "", "timed out")
        except OSError as e:
            return subprocess.CompletedProcess(argv, 127, "", str(e))
        done.stderr = redact(done.stderr)
        return done

    return run


def unreachable(why: str, command: str | None = "fr isolation up") -> SettingsError:
    """The R23 reachability refusal. *command* is the one that refused, whose own
    `--no-fetch` is the remedy; None for a command that has no such flag."""
    remedy = (
        f"; `{command} --no-fetch` reads the last fetched origin/{CONFIG_BRANCH} and "
        f"origin/{QUIET_BRANCH} instead"
        if command is not None
        else ""
    )
    return SettingsError(
        f"origin is unreachable ({why}): fr reads the quiet switch ({SWITCH_SOURCE}) at "
        "`fr isolation up` and `fr run start` and will not guess the placement without it "
        f"(R23). Check the remote with `git remote -v`{remedy}"
    )


def fetch_switch(
    root: Path,
    *,
    no_fetch: bool = False,
    network: Network | None = None,
    command: str = "fr isolation up",
) -> str:
    """Fetch `origin/fr` and `origin/fr-config` and return the placement the switch names
    (`quiet` or `repo`).

    No `origin` is `repo`, with nothing fetched. `--no-fetch` reads the last fetched refs
    and says so (it is not a reachability check). Otherwise an origin that cannot be
    reached refuses; a branch origin does not have deletes its stale tracking ref, so a
    deleted switch is noticed (the sticky check then refuses in a quiet workspace).

    Under quiet both worktrees are then brought up to their refs: the `fr-config` one
    only when that branch exists (`ensure_config_worktree` adopts it). Entering a
    workspace fetches and never pushes (spec 2026-11-19-event-driven-a-la-carte §B; plan
    decision p2-create-at-init-and-migration): fr creates `fr-config` only at the
    migration and at `fr settings init --quiet`, and until then a configuration read
    refuses, naming both (`fr.config.space.ConfigSpace._missing`)."""
    root = Path(root)
    if not _has_origin(root):
        return paths.REPO
    net = network or _default_network(root)
    if no_fetch:
        print(
            f"fr: --no-fetch: reading the last fetched origin/{CONFIG_BRANCH} and "
            f"origin/{QUIET_BRANCH} for the placement (not a reachability check)",
            file=sys.stderr,
        )
    else:
        _fetch_both(root, net, command)
    placement = paths.QUIET if read_switch(root) is not None else paths.REPO
    if placement == paths.QUIET:
        fast_forward(root)
        ensure_config_worktree(root)
    return placement


_BRANCHES: Final = (
    (QUIET_REF, FETCH_REFSPEC, paths.MEMORY_REF),
    (CONFIG_REF, CONFIG_FETCH_REFSPEC, paths.SWITCH_REF),
)


def _fetch_both(root: Path, net: Network, command: str | None) -> None:
    """One probe, one fetch: the branches origin has are fetched, the tracking ref of a
    branch it does not have is deleted."""
    # `fr` last: callers that recognise the switch probe by its last argument still do
    probe = net(["git", "ls-remote", "--exit-code", "origin", CONFIG_REF, QUIET_REF])
    if probe.returncode not in (0, 2):
        raise unreachable((probe.stderr or probe.stdout or "git ls-remote failed").strip(), command)
    present = {
        line.split("\t", 1)[1]
        for line in (probe.stdout if probe.returncode == 0 else "").split("\n")
        if "\t" in line
    }
    specs = []
    for head, spec, tracking in _BRANCHES:
        if head in present:
            specs.append(spec)
        elif _git(root, "rev-parse", "--verify", "--quiet", tracking).returncode == 0:
            _git(root, "update-ref", "-d", tracking)
    if specs:
        fetched = net(["git", "fetch", "--no-tags", "origin", *specs])
        if fetched.returncode != 0:
            raise unreachable((fetched.stderr or "git fetch failed").strip(), command)


def ensure_config_branch(root: Path, *, network: Network | None = None) -> bool:
    """Create `origin/fr-config` from the old switch when the old one is the only switch
    (S1 R5, R6): one orphan commit whose tree is `.fr/settings.yaml`, holding the old
    root settings.yaml's bytes, pushed with a plain push (never forced). Whether it
    pushed. Nothing to do when `origin/fr-config` already holds settings or there is no
    old switch. Called by `fr settings init --quiet` and the migration only (decision
    p2-create-at-init-and-migration), never on entering a workspace. The rest of `.fr/`
    (the product's `ci.yaml` and the like) moves with `fr migrate artifacts --yes` (R11)."""
    root = Path(root)
    new, old = switch_texts(root)
    if new is not None or old is None:
        return False
    from fr.git_policy.templates import fr_message

    message = fr_message(root, "chore(fr): move the quiet switch to fr-config")
    try:
        write_branch_file(
            root, CONFIG_BRANCH, paths.SWITCH_REF, paths.SWITCH_SETTINGS, old[1], message,
            network=network,
        )  # fmt: skip
    except SettingsError:
        # Another clone may have created it meanwhile: that one stands, if it holds settings.
        _fetch_both(root, network or _default_network(root), None)
        if switch_texts(root)[0] is None:
            raise
        return False
    print(
        f"fr: created origin/{CONFIG_BRANCH} holding {paths.SWITCH_SETTINGS} (the quiet switch, "
        f"copied from origin/{QUIET_BRANCH}:{paths.LEGACY_SWITCH_SETTINGS}; S1 R5)",
        file=sys.stderr,
    )
    return True


Push = Callable[[Path, str], None]
"""Pushes one branch (`fr` or `fr-config`) to origin and fetches its tracking ref."""


def write_switch(
    root: Path,
    text: str,
    message: str,
    *,
    network: Network | None = None,
    push: Push | None = None,
) -> Opened | None:
    """Write the quiet switch (R5, R6; plan decision p2-config-changes-by-pr).

    When origin has no `fr-config` yet, this is its creation (`fr settings init`, the
    migration): `.fr/settings.yaml` on a new orphan `fr-config`, then the same bytes as
    the root `settings.yaml` on `fr` (`write_legacy`). When `fr-config` already holds
    *text*, only the legacy copy is landed, so a retry after a partial failure converges.
    Any other change to an existing `fr-config` is reviewed: fr opens a pull request from
    `fr-config-change/<slug>` (`fr.config.change.open_change`) and returns its URL; the
    legacy copy follows after the merge (`_settle_differing`).

    The legacy copy is kept only before fr 9.2: past the end of S1's transition
    (`fr.config.transition.keeps_old_copy`) only `fr-config` is written, and the old file
    is never rewritten or deleted (spec 2026-11-28-s1-followups R4); every write there
    still makes sure origin has the `fr` branch (`ensure_memory_branch`), which the old
    copy used to create."""
    root = Path(root)
    net = network or _default_network(root)
    _fetch_both(root, net, None)
    common = paths._common_dir(root)
    exists = common is not None and _ref_sha(common, paths.SWITCH_REF) is not None
    new, _ = switch_texts(root)
    if exists and (new is None or new[1] != text):
        from fr.config.change import describe, open_change

        if not transition.keeps_old_copy():  # review d-r3: a switch whose `fr` never landed
            ensure_memory_branch(root, message, network=net, push=push)

        _check_config_refs(root)
        url = open_change(
            root,
            product=root,
            remote=_git(root, "config", "--get", "remote.origin.url").stdout.strip(),
            base_branch=CONFIG_BRANCH,
            base_ref=paths.SWITCH_REF,
            rel=paths.SWITCH_SETTINGS,
            text=text,
            message=message,
        )
        after = (
            f"; once it merges, fr brings the old copy on `{QUIET_BRANCH}` in step (before fr 9.2)"
            if transition.keeps_old_copy()
            else ""
        )
        print(
            f"fr: {describe(url)}: the change to {paths.SWITCH_SETTINGS} waits for review on "
            f"`{CONFIG_BRANCH}`{after}",
            file=sys.stderr,
        )
        _CACHE.clear()
        return url
    if not exists:
        write_branch_file(
            root, CONFIG_BRANCH, paths.SWITCH_REF, paths.SWITCH_SETTINGS, text, message,
            network=net, push=push,
        )  # fmt: skip
    if transition.keeps_old_copy():
        write_legacy(root, text, message, network=net, push=push)
    else:
        ensure_memory_branch(root, message, network=net, push=push)
    _CACHE.clear()
    return None


_LEGACY_ATTEMPTS: Final = 3
"""How many times `write_legacy` refetches and retries a push origin refused as not a
fast-forward (another clone pushed to `fr` meanwhile)."""


class _NotFastForwardError(SettingsError):
    """Origin refused a push because its branch moved meanwhile."""


def write_legacy(
    root: Path,
    text: str,
    message: str,
    *,
    network: Network | None = None,
    push: Push | None = None,
) -> None:
    """Make the root `settings.yaml` on `fr` hold *text* (R6), robust against the memory
    branch moving: fetch `fr` immediately before committing, bring the local `fr` onto it
    (fast-forward, or a rebase of fr's own unpushed commits), commit, push; a push refused
    as not a fast-forward is retried a bounded number of times. Nothing is ever forced.
    *push* (`fr placement move`'s own pusher) replaces the plain push; its refusal is not
    retried."""
    root = Path(root)
    net = network or _default_network(root)
    for _ in range(_LEGACY_ATTEMPTS):
        fetched = net(["git", "fetch", "--quiet", "--no-tags", "origin", FETCH_REFSPEC])
        if fetched.returncode != 0:
            probe = net(["git", "ls-remote", "--exit-code", "origin", QUIET_REF])
            if probe.returncode != 2:
                raise unreachable((fetched.stderr or "git fetch failed").strip(), None)
        _onto_memory(root)
        try:
            write_branch_file(
                root, QUIET_BRANCH, paths.MEMORY_REF, paths.LEGACY_SWITCH_SETTINGS, text,
                message, network=net, push=push,
            )  # fmt: skip
            return
        except _NotFastForwardError:
            continue
    raise SettingsError(
        f"placement quiet: origin's `{QUIET_BRANCH}` kept moving while fr wrote the old "
        f"switch ({paths.LEGACY_SWITCH_SETTINGS}); {_LEGACY_ATTEMPTS} attempts were refused "
        "as not fast-forwards. Nothing was forced; run the command again"
    )


def _onto_memory(root: Path) -> None:
    """Bring the local `fr` (its worktree) onto the freshly fetched `origin/fr`: a
    fast-forward when behind, a rebase of fr's own unpushed commits when the two
    diverged. A rebase that stops refuses (and is aborted), never resolved by guessing."""
    common = paths._common_dir(root)
    if common is None or _ref_sha(common, paths.MEMORY_REF) is None:
        return
    if _git(root, "rev-parse", "--verify", "--quiet", QUIET_REF).returncode != 0:
        return
    wt = ensure_worktree(root)
    with fr_worktree_lock(wt):
        if _git(wt, "merge-base", "--is-ancestor", "HEAD", paths.MEMORY_REF).returncode == 0:
            _git(wt, "merge", "--ff-only", "--quiet", paths.MEMORY_REF)
            return
        if _git(wt, "merge-base", "--is-ancestor", paths.MEMORY_REF, "HEAD").returncode == 0:
            return
        done = _git(wt, "rebase", "--quiet", paths.MEMORY_REF)
        if done.returncode != 0:
            _git(wt, "rebase", "--abort")
            raise SettingsError(
                f"placement quiet: the local `{QUIET_BRANCH}` holds unpushed commits that do "
                f"not rebase onto origin/{QUIET_BRANCH} "
                f"({(done.stderr or done.stdout).strip()}); fr refuses rather than guess. "
                f"Inspect them (`git -C {wt} log origin/{QUIET_BRANCH}..HEAD`) and retry"
            )


def write_branch_file(
    root: Path,
    branch: str,
    tracking: str,
    rel: str,
    text: str,
    message: str,
    *,
    network: Network | None = None,
    push: Push | None = None,
) -> None:
    """Make *rel* on origin's *branch* hold *text*: an orphan commit when neither origin
    nor this clone has the branch, else a commit in its worktree; then a plain push and
    a fetch of *tracking*. A push origin refuses raises `SettingsError`, naming it."""
    net = network or _default_network(root)
    common = paths._common_dir(root)
    local = _git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}^{{commit}}")
    remote = _ref_sha(common, tracking) if common is not None else None
    if branch == CONFIG_BRANCH:
        _check_config_refs(root)  # never adopt, or push, a branch that is not one
    created = None
    if remote is None and local.returncode != 0:
        created = _orphan_commit(root, {rel: text}, message)
        _git(root, "update-ref", f"refs/heads/{branch}", created, "0" * 40)
    else:
        path = worktree_path(root).parent / branch
        wt = _ensure_linked(root, path, branch, tracking)
        _fast_forward_linked(root, wt, branch, tracking)
        with fr_worktree_lock(wt):
            _check_owner(root, wt, branch)
            target = wt / rel
            try:
                current = target.read_text()
            except OSError:
                current = None
            if current != text:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text)
                _git(wt, "add", "--", rel)
                done = _git(wt, *PLACEMENT_COMMIT, "--quiet", "-m", message, "--", rel)
                if done.returncode != 0:
                    raise SettingsError(
                        f"placement quiet: cannot commit {rel} on `{branch}`: "
                        f"{(done.stderr or done.stdout).strip()}"
                    )
            _publish(root, branch, tracking, remote, created, rel, net, push)
        return
    _publish(root, branch, tracking, remote, created, rel, net, push)


def _publish(
    root: Path,
    branch: str,
    tracking: str,
    remote: str | None,
    created: str | None,
    what: str,
    net: Network,
    push: Push | None,
) -> None:
    """Push the local *branch* to origin unless origin's *remote* tip is already it, then
    move *tracking* to it. A refused push deletes a root commit fr *created* for it, so no
    unrelated root is left behind to be adopted, and raises `SettingsError` naming *what*.
    Nothing is ever forced."""
    head = _git(root, "rev-parse", f"refs/heads/{branch}").stdout.strip()
    if remote == head:
        return
    if push is not None:
        push(root, branch)
        return
    pushed = net(["git", "push", "--quiet", "origin", f"refs/heads/{branch}:refs/heads/{branch}"])
    if pushed.returncode != 0:
        if created is not None:  # never leave an unrelated root behind to be adopted
            _git(root, "update-ref", "-d", f"refs/heads/{branch}", created)
        why = (pushed.stderr or pushed.stdout or "").lower()
        refused = (
            _NotFastForwardError
            if ("non-fast-forward" in why or "fetch first" in why)
            else SettingsError
        )
        raise refused(
            f"placement quiet: origin refused the push of `{branch}` ({what}): "
            f"{(pushed.stderr or pushed.stdout or 'git push failed').strip()}. Nothing was "
            "forced; fix the remote (or pull its changes) and retry"
        )
    fetched = net(
        ["git", "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{branch}:{tracking}"]
    )
    if fetched.returncode != 0:
        # lens review l-errors-r8: the push landed, so origin's branch IS *head*; the
        # tracking ref follows it, or every later read would see the old tip
        _git(root, "update-ref", tracking, head)


def ensure_memory_branch(
    root: Path,
    message: str,
    *,
    network: Network | None = None,
    push: Push | None = None,
) -> None:
    """Make sure origin has the `fr` branch, where a quiet repo keeps fr's artifacts: when
    neither origin (as last fetched) nor this clone has it, push an EMPTY orphan `fr`.

    Before fr 9.2 the old settings copy (`write_legacy`) created this branch as a side
    effect. Past the gate fr never writes that copy (spec 2026-11-28-s1-followups R4), but
    every quiet command still starts by creating the `fr` worktree from `origin/fr`
    (`ensure_worktree`), so a switch made without the branch left a repo that could run
    nothing. The branch holds only the placement README (epics-off-repo R15), never the
    old copy.

    Another clone may have pushed `fr` after this one last fetched: origin then refuses the
    push as not a fast-forward, and a refetch that finds origin's `fr` is success (the
    created root is already deleted by `_publish`)."""
    from fr.placement.readme import README_TEXT

    root = Path(root)
    net = network or _default_network(root)
    common = paths._common_dir(root)
    remote = _ref_sha(common, paths.MEMORY_REF) if common is not None else None
    local = _git(root, "rev-parse", "--verify", "--quiet", f"{QUIET_REF}^{{commit}}")
    if remote is not None or local.returncode == 0:
        return
    created = _orphan_commit(root, {paths.README_FILE: README_TEXT}, message)
    _git(root, "update-ref", QUIET_REF, created, "0" * 40)
    try:
        _publish(root, QUIET_BRANCH, paths.MEMORY_REF, None, created, "a new branch", net, push)
    except _NotFastForwardError:
        fetched = net(["git", "fetch", "--quiet", "--no-tags", "origin", FETCH_REFSPEC])
        if fetched.returncode != 0 or common is None or _ref_sha(common, paths.MEMORY_REF) is None:
            raise


def create_config_branch(
    root: Path,
    files: dict[str, str],
    message: str,
    *,
    network: Network | None = None,
    executable: Collection[str] = (),
) -> None:
    """Create origin's `fr-config` as ONE orphan commit holding *files* (tree path ->
    text), pushed with a plain push (never forced): the migration's creation of the
    configuration space (S1 R10, plan decision p2-create-at-init-and-migration). A push
    origin refuses raises `SettingsError` and leaves no local branch behind, or
    `BranchRaceError` when origin now has a `fr-config` (another host created it first,
    as stealth's `_create_branch` says). Refuses when origin or this clone already has a
    `fr-config`: a change to an existing one is a pull request
    (`fr.config.change.open_change`)."""
    net = network or _default_network(root)
    common = paths._common_dir(root)
    local = _git(root, "rev-parse", "--verify", "--quiet", f"{CONFIG_REF}^{{commit}}")
    if local.returncode == 0 or (common is not None and _ref_sha(common, paths.SWITCH_REF)):
        raise SettingsError(
            f"placement quiet: `{CONFIG_BRANCH}` exists already; fr changes it only by a pull "
            "request"
        )
    created = _orphan_commit(root, files, message, executable=executable)
    _git(root, "update-ref", CONFIG_REF, created, "0" * 40)
    pushed = net(["git", "push", "--quiet", "origin", f"{CONFIG_REF}:{CONFIG_REF}"])
    if pushed.returncode != 0:
        _git(root, "update-ref", "-d", CONFIG_REF, created)
        probe = net(["git", "ls-remote", "--exit-code", "origin", CONFIG_REF])
        if probe.returncode == 0:  # lens review l-errors-r2: another host created it first
            from fr.settings import BranchRaceError

            raise BranchRaceError(
                f"placement quiet: another host created `{CONFIG_BRANCH}` on origin first "
                "(this clone's push was refused); nothing was forced (review p4-r1)"
            )
        raise SettingsError(
            f"placement quiet: origin refused the push of the new `{CONFIG_BRANCH}`: "
            f"{(pushed.stderr or pushed.stdout or 'git push failed').strip()}. Nothing was "
            "forced and nothing was removed from the product"
        )
    net(["git", "fetch", "--quiet", "--no-tags", "origin", CONFIG_FETCH_REFSPEC])


def _orphan_commit(
    root: Path, files: dict[str, str], message: str, *, executable: Collection[str] = ()
) -> str:
    """A parentless commit holding exactly *files* (path -> text), made with plumbing in
    a private index, so no working tree is touched; a path in *executable* is committed
    `100755` (a moved `.fr/candidate-install` stays runnable)."""
    import tempfile

    from fr.git import git_argv, git_env

    with tempfile.TemporaryDirectory() as tmp:
        env = git_env({"GIT_INDEX_FILE": str(Path(tmp) / "index")})

        def run(*args: str, stdin: str | None = None) -> str:
            done = subprocess.run(
                git_argv(root, *args),
                cwd=root,
                env=env,
                input=stdin,
                capture_output=True,
                text=True,
                timeout=_NETWORK_TIMEOUT_S,
                check=False,
            )
            if done.returncode != 0:
                raise SettingsError(
                    f"placement: `git {' '.join(args)}` failed: {done.stderr.strip()}"
                )
            return done.stdout.strip()

        for rel, text in files.items():
            blob = run("hash-object", "-w", "--stdin", stdin=text)
            mode = "100755" if rel in executable else "100644"
            run("update-index", "--add", "--cacheinfo", f"{mode},{blob},{rel}")
        tree = run("write-tree")
        return run("commit-tree", tree, "-F", "-", stdin=message)
