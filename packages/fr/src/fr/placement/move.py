"""Moving a repo between placements (spec 2026-11-04-repo-feature-settings R27; plan
2026-11-12-placement-resolver phase 7).

`fr placement move --to repo|quiet|stealth [--tracking <repo>@<branch>]` moves a whole
repo's artifacts, archived features included; `--run <id>` moves one stealth run out of
its tracking repo. Four steps, as data (`STEP_FUNCS`), always in this order:

- **copy** makes the destination's commits, and publishes nothing. From `repo` it reads the
  default branch (`move_tree`) and asks the rules that the conversion of an old branch asks
  (`join`) which files are one feature and where each goes, so a placement branch has one
  layout whoever made it; the commits are the conversion's too (`move_write`,
  `convert.commit_steps`), dated as the product merged each file, so the fold freezes a
  feature where it merged. From quiet to stealth each feature's directory goes over as it is.
  Into `repo` the one inverse (`move_back`) gives every file the name it had, on a branch off
  the default ref, which lands through a PR. Out of quiet only what merged goes to `repo`,
  frozen at its merge: an unmerged feature is a live branch's, and `fr placement
  migrate-branch` moves it.
- **verify** reads the copy through the layout every reader asks, and the source by other
  code (`move_check`), and refuses, naming each difference, unless they say the same.
- **switch** publishes the copy (one plain push of `fr`; into stealth one compare-and-swap
  push behind the privacy guard) and then makes the destination the placement: the switch
  commit, or `placement: repo` written there by a NEW commit (never a force push). Into
  `repo` it waits, paused, until the copy has landed on the default ref.
- **remove**: out of `repo`, a branch deleting the files from the default branch,
  pushed, with the reminder that git history still holds them and how to open its PR:
  `fr pr create` under `git.pr: auto`; under ask, where the branch has no run to record
  an approval on, `--open-removal-pr` for the move to quiet, else a draft the operator
  opens. Nothing is pushed to the default branch and no PR is opened.

Every step is idempotent and the state file `<git common dir>/fr-placement-move.json`
records the ones done, so a move killed anywhere completes when re-run, and a different
move refuses while one is in progress. A move refuses while any workspace of the repo
has uncommitted work.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from fr.artifacts import paths
from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.clean_index import AFTER, REPO_DIR
from fr.artifacts.layout import tree_of
from fr.debt import sweep as _debt_sweep
from fr.placement import (
    forms,
    move_back,
    move_check,
    move_paths,
    move_tree,
    move_write,
    refhistory,
    resume,
    unconverted,
)
from fr.placement.move_git import (
    _ZERO,
    MoveError,
    _commit_tree,
    _files,
    _git,
    _ok,
    _sha,
    _tree,
    foreign,
    inside,
    refuse_foreign,
)
from fr.placement.move_tree import Source
from fr.placement.resume import STATE_NAME
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.config.change import Opened
    from fr.git_policy.writer import Prompt, RemoteWriteGate

STEPS: Final = ("copy", "verify", "switch", "remove")
BODY_NAME: Final = "fr-placement-move-pr.md"
TARGETS: Final = (paths.REPO, paths.QUIET, paths.STEALTH)
_FR_REF: Final = "refs/heads/fr"


class _PausedError(Exception):
    """A step waits on the operator (the copy into `repo` is not merged yet)."""


class _SourceMovedError(Exception):
    """The source changed after the copy (a feature merged meanwhile): the move copies
    again rather than switch on a stale copy (review p7-r1)."""


MAX_RECOPIES: Final = 3
"""How many times one invocation re-copies a source that keeps moving before it refuses
and asks for a re-run."""


_QUIET_BRANCHES: Final = ("fr", "fr-config")
"""Quiet's own branches, the memory and the configuration branch (S1 R5)."""


def _push_fr_branch(root: Path, branch: str = "fr") -> None:
    """A plain push of quiet's `fr` (or `fr-config`) branch to origin (never forced), then
    its tracking ref. The branches this module pushes itself: a product branch goes
    through `fr.git_policy.product.push_product_branch` (`_push_product`, review
    pr1431-r1)."""
    _git(root, "push", "--quiet", "origin", f"refs/heads/{branch}:refs/heads/{branch}")
    _git(root, "fetch", "--quiet", "--no-tags", "origin",
         f"+refs/heads/{branch}:refs/remotes/origin/{branch}")  # fmt: skip


def _push_branch(root: Path, branch: str, ctx: Ctx | None = None) -> None:
    """Every push this module makes: quiet's `fr` and `fr-config` themselves (never
    gated), any other branch through the one product pusher, behind the move's
    remote-write gate (spec 2026-11-30-push-settings-gate R3)."""
    if branch in _QUIET_BRANCHES:
        _push_fr_branch(root, branch)
    else:
        if ctx is None:
            raise MoveError(f"fr placement move: no move context to gate the push of {branch}")
        _push_product(root, branch, ctx)


def _prompt() -> Prompt:
    """The operator's terminal; tests replace this factory."""
    from fr.ops.apply import TtyPrompt

    return TtyPrompt()


_GIT_MODES: Final = ("auto", "ask")


def _move_gate(ctx: Ctx) -> RemoteWriteGate:
    """The move's gate, from the effective settings read when the MOVE started (R3): a
    move whose source or destination is stealth asks for both `git.push` and `git.pr`,
    whatever the file says. The modes are kept in the move's state, so a re-run after a
    refusal keeps them: by then the switch may have moved the repo to a placement whose
    settings say something else (review p1-r1: a repo-to-quiet move refused at its
    removal push would otherwise read quiet's `auto` and push unasked). A state file an
    older fr wrote holds none, and the settings are read now. Raises `SettingsError` as
    the loader does, on a move's start.

    The state file is untracked and editable, so a resume never trusts it alone
    (l-security-r1): it takes the stricter of the kept and the current modes (`ask` wins
    per key), and asks for both when the kept `from`, the current placement or `--to` is
    stealth. Current settings it cannot read leave the kept modes as they are."""
    from fr.git_policy.writer import RemoteWriteGate, gate_for

    stealthy = paths.STEALTH in (ctx.source, ctx.to)
    kept = ctx.state.get("git")
    if isinstance(kept, dict) and kept.get("push") in _GIT_MODES and kept.get("pr") in _GIT_MODES:
        modes = _stricter(kept, _modes_now(ctx.root))
        if stealthy or _placement_now(ctx.root) == paths.STEALTH:
            modes = {"push": "ask", "pr": "ask"}
        ctx.state["git"] = modes
        return RemoteWriteGate(modes["push"], modes["pr"], _prompt())
    gate = gate_for(ctx.root, force_ask=stealthy, prompt=_prompt())
    ctx.state["git"] = gate.modes
    return gate


def _modes_now(root: Path) -> dict[str, str] | None:
    """The current effective `git.push` / `git.pr`, or None when fr cannot read them."""
    from fr.settings import SettingsError, load_settings

    try:
        git = load_settings(root).settings.git
    except SettingsError:
        return None
    return {"push": git.push, "pr": git.pr}


def _stricter(kept: dict[str, Any], now: dict[str, str] | None) -> dict[str, str]:
    """Per key, `ask` when either side says `ask`."""
    return {
        key: "ask" if "ask" in (kept[key], (now or {}).get(key)) else "auto"
        for key in ("push", "pr")
    }


def _placement_now(root: Path) -> str:
    """The repo's placement now; one fr cannot read counts as stealth (fail closed: the
    gate then asks, which a terminal answers)."""
    try:
        return _current(root)
    except Exception:  # noqa: BLE001 — unknown placement asks
        return paths.STEALTH


def _product_pushes(ctx: Ctx) -> list[str]:
    """Every product-side branch this move may push, so the one question names them all
    (review p1-r3): the copy-back branch of a move to repo, and the removal branch of a
    repo-wide move out of a placement other than quiet."""
    out: list[str] = []
    if ctx.to == paths.REPO and ctx.run is None:
        out.append(COPY_BRANCH)
    if ctx.source != paths.QUIET and ctx.run is None:
        out.append(f"chore/fr-placement-move-to-{ctx.to}")
    return out


def _push_product(root: Path, branch: str, ctx: Ctx) -> None:
    """A side branch this move opened on the product repo (the copy back, the removal),
    pushed through the one product pusher, so stealth's guard holds on it too. The gate
    asks first under `git.push: ask` (or stealth at either end); a refusal leaves the move
    resumable."""
    from fr.git_policy.product import push_product_branch
    from fr.git_policy.push import PushRefusedError
    from fr.git_policy.writer import RemoteWrite, RemoteWriteRefused

    if ctx.gate is None:
        ctx.gate = _move_gate(ctx)
    try:
        ctx.gate.approve(
            [RemoteWrite("push", branch)],
            may=[RemoteWrite("push", b) for b in _product_pushes(ctx) if b != branch],
        )
    except RemoteWriteRefused as e:
        raise MoveError(
            f"fr placement move: stopped before pushing {branch}: {e}; re-run "
            f"{resume.command({'to': ctx.to, **ctx.state})} at a terminal to continue"
        ) from e
    if ctx.gate.approved and CARRIED in ctx.state:
        # The operator may have waited at the question while fr-config changed.
        _verify_carried(ctx)
    try:
        push_product_branch(root, "origin", branch, rev=f"refs/heads/{branch}")
    except PushRefusedError as e:
        raise MoveError(f"fr placement move: {e}") from e


def _fr_message(root: Path, text: str) -> str:
    from fr.git_policy.templates import fr_message

    try:
        return fr_message(root, text)
    except SettingsError:
        return text


# --- the move's context and state ---------------------------------------------------------


def state_path(root: Path) -> Path:
    common = paths._common_dir(Path(root))
    if common is None:
        raise MoveError(f"fr placement move: {root} is not a git checkout")
    return common / STATE_NAME


@dataclass
class Ctx:
    root: Path
    to: str
    source: str
    state: dict[str, Any]
    emit: Callable[[str], None]
    tracking: Any = None  # StealthRef
    run: str | None = None
    gate: RemoteWriteGate | None = field(default=None, repr=False)
    """The remote-write gate, built once per `move()` invocation (R3)."""
    keep_config: str | None = None
    """`--keep-config-from-branch <sha>`: the `fr-config` tip whose files beyond the
    product's the operator reviewed; the move keeps exactly those (l-security-r2)."""
    _read: Source | None = field(default=None, repr=False)
    _back: move_back.Back | None = field(default=None, repr=False)

    def save(self) -> None:
        path = state_path(self.root)
        write_text_atomic(path, json.dumps(self.state, indent=2, sort_keys=True) + "\n")

    def told(self, line: str) -> None:
        """`emit`, for a line that may name a file of a branch, or quote one."""
        self.emit(forms.plain(line))

    def default_ref(self) -> str:
        from fr.placement.merged import default_ref

        ref, why = default_ref(self.root)
        if ref is None:
            raise MoveError(f"fr placement move: {why}")
        return ref

    def default_tip(self) -> str:
        sha = _sha(self.root, self.default_ref())
        if sha is None:
            raise MoveError("fr placement move: the default ref names no commit")
        return sha

    def forget(self) -> None:
        """Nothing is copied: the next copy reads the source as it is then."""
        for key in ("source_sha", "source_print", "copy", "parent"):
            self.state.pop(key, None)
        self._read = self._back = None

    def pinned(self) -> str:
        """The commit of the source that this move copies: of the default branch, or of the
        placement branch it leaves."""
        sha = self.state.get("source_sha")
        if not sha:
            sha = self.default_tip() if self.source == paths.REPO else _quiet_tip(self.root)
            self.state["source_sha"] = sha
        return str(sha)

    def artifacts(self) -> Source:
        """What a move out of the `repo` placement carries."""
        if self._read is None:
            default = self.default_ref().removeprefix("refs/remotes/origin/")
            self._read = move_tree.read(self.root, self.pinned(), default, self.told)
        return self._read

    def back(self) -> move_back.Back:
        """What a move back to the `repo` placement puts in the product."""
        if self._back is None:
            self._back = move_back.whole(self.root, self.pinned(), self.root)
        return self._back

    # The source's digest (review p7-r1): taken at copy, compared at verify and at switch,
    # so a move never switches on a copy the source has moved past.

    def print_of(self, sha: str) -> str:
        """One value for what this move carries of its source at *sha*."""
        if self.source == paths.REPO:
            tree = _tree(self.root, sha)
            return move_tree.digest({p: v for p, v in tree.items() if not foreign(p)})
        if self.to == paths.REPO:
            return move_tree.digest(move_back.whole(self.root, sha, self.root).files)
        tops = tuple(f"{top}/" for top in tree_of(paths.QUIET).tops(epics=True))
        tree = _tree(self.root, sha)
        return move_tree.digest({p: v for p, v in tree.items() if p.startswith(tops)})

    def check_source(self, step: str) -> None:
        """Raise `_SourceMovedError` when the source moved since the copy. A run has one writer,
        this workspace, which the move found clean. A copy that nothing may replace any more is
        what the move ends with, whatever the source got since."""
        if self.run is not None or FINAL in self.state:
            return
        if self.source == paths.REPO:
            _git(self.root, "fetch", "--quiet", "--no-tags", "origin", check=False)
            now = self.default_tip()
        else:
            now = _quiet_tip(self.root)
        if now != self.pinned() and self.print_of(now) != self.state.get("source_print"):
            raise _SourceMovedError(
                f"the source (placement {self.source}) changed since the copy (a feature "
                f"merged or changed meanwhile): copying again before {step}"
            )


def _quiet_tip(root: Path) -> str:
    """The commit that origin has `fr` at, fetched."""
    from fr.placement import quiet

    _git(root, "fetch", "--quiet", "--no-tags", "origin", quiet.FETCH_REFSPEC, check=False)
    sha = _sha(root, paths.MEMORY_REF)
    if sha is None:
        raise MoveError("fr placement move: origin/fr cannot be read")
    return sha


# --- workspaces: the precondition, and the placement a workspace records ------------------


def _places(root: Path) -> list[tuple[Path, str | None]]:
    """Every checkout a move reads or writes through, once each: the checkout fr runs in,
    every workspace of the repo, quiet's `fr` worktree and every stealth tracking clone."""
    from fr.isolation.types import list_states
    from fr.placement import quiet, stealth

    places: list[tuple[Path, str | None]] = [
        (Path(root), None),
        *((s.worktree, s.branch) for s in list_states(Path(root))),
    ]
    frwt = quiet.worktree_path(root)
    places.append((frwt, quiet.QUIET_BRANCH))
    if frwt.parent.is_dir():
        places += [
            (p, "tracking clone") for p in sorted(frwt.parent.glob(f"{stealth.WORKTREE_PREFIX}*"))
        ]
    seen: set[Path] = set()
    out: list[tuple[Path, str | None]] = []
    for where, branch in places:
        if not where.is_dir() or not (where / ".git").exists():
            continue
        real = where.resolve()
        if real not in seen:
            seen.add(real)
            out.append((where, branch))
    return out


def pending_boundaries(root: Path) -> list[str]:
    """Every checkout of `_places` holding a run's boundary that is committed and not yet
    published (`fr.git_policy.boundaries.outgoing` against its own branch on origin), or an
    interrupted publication: a move would carry it to a destination the run never published
    to, so it waits until `fr run advance <run>` has published it. A checkout that cannot be
    read is reported too: fr cannot tell that nothing waits there."""
    from fr.git_policy import boundaries
    from fr.git_policy.push import PushRefusedError

    out: list[str] = []
    for where, label in _places(root):
        try:
            branch = _git(where, "branch", "--show-current").decode().strip()
            pending = boundaries.outgoing(where, f"refs/remotes/origin/{branch or 'HEAD'}")
            if pending or boundaries.marker(where).exists():
                keys = ", ".join(r.key for _, r in pending) or "an interrupted publication"
                out.append(
                    f"{where}{f' ({label})' if label else ''}: boundary {keys} is not "
                    "published; finish it with `fr run advance <run>` first"
                )
        except (MoveError, PushRefusedError, OSError, subprocess.TimeoutExpired) as exc:
            out.append(f"{where}: whether a boundary waits to publish cannot be read: {exc}")
    return out


def dirty_workspaces(root: Path) -> list[str]:
    """Every workspace of the repo (and the checkout fr runs in) with uncommitted work,
    and fr's own clones a move writes through (review pr1431-n2): quiet's `fr` worktree,
    whose index the copy resets, and every stealth tracking clone of this repo."""
    out: list[str] = []
    for where, branch in _places(root):
        try:
            status = (
                _git(where, "status", "--porcelain", "--untracked-files=normal").decode().rstrip()
            )
        except (MoveError, OSError, subprocess.TimeoutExpired) as exc:
            raise MoveError(f"fr placement move: cannot read status in {where}: {exc}") from exc
        if status:
            first = status.splitlines()[0][3:]
            out.append(f"{where}{f' ({branch})' if branch else ''}: {first}")
    return out


# --- what is in flight: the move waits for it (spec 2026-12-09-quiet-cutover R44) -------

OpenHeads = Callable[[str], list[str]]
"""The forge port: the head branch of every open PR of the repo `owner/repo`; raises when
the forge cannot be read."""
QueueBusy = Callable[[Path], list[str]]
"""The triage port the command fills (`fr.triage.move_blockers.busy`): one line per queue
entry building, testing or green and per close-out under way. `fr.placement` imports no
`fr.triage`."""
BOOKKEEPING_HEADS: Final = (
    "chore/archive-",
    "chore/closeout-",
    "chore/triage-state-",
    _debt_sweep.BRANCH,
)
"""The head prefixes of fr's archive, close-out, state-export and debt-sweep archive PRs:
one open means work the move would strand (R44). The sweep's branch is read from its owner
(review p4-r5); the triage prefixes are `fr.triage`'s, which `fr.placement` does not
import."""
CHANGES_DIR: Final = ".changes"


def _origin_slug(root: Path) -> str | None:
    """`owner/repo` of origin, or None when its URL names no forge (a local bare remote, as
    `fr.config.change` reads it): then there is no PR to read."""
    from fr._hosts import slug_from_url

    url = _git(root, "config", "--get", "remote.origin.url", check=False).decode().strip()
    if not url or not ("://" in url or "@" in url) or url.startswith("file://"):
        return None
    slug = slug_from_url(url)
    return slug.removesuffix(".git") if slug else None


OPEN_PR_LIMIT: Final = 1000
"""The most open PRs the move reads; a repo with more refuses rather than read a cut list."""


def _forge_open_heads(root: Path, slug: str) -> list[str]:
    """The default `OpenHeads`: the client for origin's forge. Asks for one more than
    `OPEN_PR_LIMIT` and raises when it gets it: a truncated list is not every open PR
    (review p4-r9)."""
    from fr.hostclient import client_for_remote

    url = _git(root, "config", "--get", "remote.origin.url").decode().strip()
    client = client_for_remote(url, root)
    prs = client.list_open_prs(slug, OPEN_PR_LIMIT + 1)
    if len(prs) > OPEN_PR_LIMIT:
        raise RuntimeError(f"{slug} has more than {OPEN_PR_LIMIT} open PRs; fr reads no more")
    return [str(pr.get("headRefName") or "") for pr in prs]


FRAGMENT_KEYS: Final = frozenset({"bump", "summary"})
"""A change fragment's keys, as `scripts/changes.py` defines them: exactly these two."""


def is_fragment(rel: str, data: bytes) -> bool:
    """Whether *rel* (below `.changes/`) is one of fr's change fragments: a YAML file
    directly in `.changes/` whose mapping has exactly `bump` and `summary` (review p4-r2).
    Another tool's files there (changie's, a changelog) are not."""
    import yaml

    name = rel.removeprefix(f"{CHANGES_DIR}/")
    if "/" in name or not name.endswith((".yaml", ".yml")):
        return False
    try:
        doc = yaml.safe_load(data.decode())
    except UnicodeDecodeError, yaml.YAMLError:
        return False
    return isinstance(doc, dict) and set(doc) == FRAGMENT_KEYS


def _unreleased_fragments(root: Path) -> list[str]:
    """Every change fragment of fr's shape (`is_fragment`) on the default ref: one no
    release consumed yet. Raises `MoveError` when the default ref cannot be read (review
    p4-r9): fr cannot tell then that none is pending."""
    from fr.placement.merged import default_ref

    ref, why = default_ref(root)
    if ref is None or _sha(root, ref) is None:
        raise MoveError(
            f"the default branch could not be read ({why or f'{ref} names no commit'}); fr "
            "will not move while it cannot tell whether a change fragment is unreleased"
        )
    found = _files(root, ref, f"{CHANGES_DIR}/")
    return sorted(p for p, (_, data) in found.items() if is_fragment(p, data))


def blockers(
    root: Path,
    *,
    forge: OpenHeads | None,
    queue: QueueBusy | None,
    emit: Callable[[str], None] = print,
) -> list[str]:
    """Why a move must wait, one line per blocker (R44): a queue entry in flight and a
    close-out under way (*queue*, when given), an open archive, close-out or triage-state PR
    (*forge*, or the forge client when None; skipped, saying so, for an origin that names no
    forge), and each unreleased change fragment on the default branch. A forge that cannot be
    read is a blocker: fr cannot tell that no such PR is open."""
    out = list(queue(Path(root)) if queue is not None else [])
    slug = _origin_slug(Path(root))
    if slug is None:
        emit("open PRs not read: origin is no forge URL, so there is no PR to read")
    else:
        try:
            heads = forge(slug) if forge is not None else _forge_open_heads(Path(root), slug)
        except Exception as e:  # noqa: BLE001 — any failure is "cannot tell", a blocker
            out.append(
                f"the open PRs of {slug} could not be read ({str(e).strip() or type(e).__name__}); "
                "fr will not move while it cannot tell whether an archive, close-out or "
                "triage-state PR is open"
            )
        else:
            out += [
                f"open PR from {head}: an archive, close-out or triage-state PR; merge or close it"
                for head in sorted(heads)
                if head.startswith(BOOKKEEPING_HEADS)
            ]
    try:
        fragments = _unreleased_fragments(Path(root))
    except MoveError as e:
        out.append(str(e))
    else:
        out += [
            f"{rel} is an unreleased change fragment on the default branch; cut the release first"
            for rel in fragments
        ]
    return out


def record_placement(root: Path, placement: str, tracking: str | None = None) -> None:
    """Rewrite the placement a workspace recorded (its `.fr-isolation` marker and its
    isolation state): the one place a live workspace changes placement, used by a run's
    move and by `fr placement migrate-branch` (R28)."""
    from fr.isolation.marker import MARKER
    from fr.isolation.types import load_state, save_state
    from fr.placement.quiet import branch_of

    marker = Path(root) / MARKER
    if marker.is_file():
        data = json.loads(marker.read_text())
        data["placement"] = placement
        if tracking is None:
            data.pop("tracking", None)
        marker.write_text(json.dumps(data, indent=2) + "\n")
    branch = branch_of(Path(root))
    if branch is None:
        return
    state = load_state(Path(root), branch)
    if state is not None:
        save_state(state.model_copy(update={"placement": placement, "tracking": tracking}))
    paths_cache_reset()


def paths_cache_reset() -> None:
    from fr.acceptance.fold import clear_fold_cache
    from fr.placement import stealth

    stealth.reset_caches()
    clear_fold_cache()


# --- copy: built here, pushed by the switch -----------------------------------------------


def _remote_branch(root: Path, branch: str) -> str | None:
    out = _git(root, "ls-remote", "--heads", "origin", f"refs/heads/{branch}").decode().split()
    return out[0] if out else None


def _tracking(ctx: Ctx) -> tuple[Any, Path, str]:
    """(the tracking ref, its synced worktree, this target's directory), checked
    reachable and no more visible than the target before anything is written (R24)."""
    from fr.placement import stealth
    from fr.placement.quiet import fr_worktree_lock

    ref = ctx.tracking
    stealth.check_reachable(ref, ctx.root)
    stealth.check_privacy(ref, stealth.origin_url(ctx.root), target_root=ctx.root)
    wt = stealth.ensure_worktree(ctx.root, ref)
    with fr_worktree_lock(wt):
        stealth.sync(wt, ref)
    return ref, wt, stealth.target_dir(ctx.root)


def _place(ctx: Ctx) -> move_write.Place:
    """The placement branch that this move writes, as its remote has it now. Under quiet, what
    this clone committed on `fr` and did not push goes along, as with every push of `fr`."""
    from fr.placement import quiet, stealth

    root = ctx.root
    if ctx.to == paths.STEALTH:
        ref, wt, target = _tracking(ctx)
        tip = _sha(wt, stealth._remote_ref(ref)) or ""
        return move_write.Place(ctx.to, wt, ref.branch, target, tip, f"{ref.shown} ({target}/)")
    remote = _remote_branch(root, quiet.QUIET_BRANCH)
    if remote is not None:
        _git(root, "fetch", "--quiet", "--no-tags", "origin", quiet.FETCH_REFSPEC)
        remote = _sha(root, paths.MEMORY_REF)
    local = _sha(root, _FR_REF)
    tip = remote or ""
    if local and local != remote and not (remote and _ok(
            root, "merge-base", "--is-ancestor", local, remote)):  # fmt: skip
        if remote is None or not _ok(root, "merge-base", "--is-ancestor", remote, local):
            raise MoveError(
                "fr placement move: refused: the local `fr` branch holds commits that origin/fr "
                "does not continue from; rename it (`git branch -m fr fr-old`) and retry"
            )
        tip = local
    return move_write.Place(ctx.to, root, quiet.QUIET_BRANCH, "", tip, "origin/fr")


EARLIER: Final = "earlier"
"""The state key with the last copy that this move published before the source changed."""
FINAL: Final = "final"
"""The state key that says the published copy is the one this move ends with."""


def _copy_or_published(ctx: Ctx) -> None:
    """The copy; where the one that this move published already stands in the way of a newer one,
    that one, as it is. What a placement branch says of a feature is written once, and its first
    version is read from all of its history, so nothing on top of a published copy can replace
    it. What the default branch got since stays there, and the remove step names it, as it does
    with what comes after the switch."""
    try:
        _copy_outside(ctx)
    except move_write.HeldError as e:
        was, tip = ctx.state.get(EARLIER), _place(ctx).tip
        if was and tip == was["copy"]:
            ctx.forget()
            ctx.state.update(was)
            ctx.state[FINAL] = True
            ctx.told(
                f"the copy that this move published ({tip[:12]}) holds some of what changed since, "
                f"and is written once: the move ends with it, as {ctx.pinned()[:12]} was. The last "
                "step names what came later"
            )
            return
        if ctx.to == paths.STEALTH:
            raise MoveError(
                f"{e}. Before that, end the move in progress: `rm "
                f"{shlex.quote(str(state_path(ctx.root)))}`"
            ) from e
        raise


def _copy_outside(ctx: Ctx) -> None:
    """The copy on a placement branch: commits that nothing names but this move's state and a
    ref of its own, on top of what the branch has."""
    root = ctx.root

    def say(message: str) -> str:
        return _fr_message(root, message)

    if ctx.source == paths.REPO:
        source = ctx.artifacts()  # every refusal of the source, before the place is asked
        place = _place(ctx)
        move_write.refuse_old_form(place)
        made = move_write.of_repo(place, source, ctx.pinned(), say)
        assert made.joined is not None
        for fid, why in made.joined.unjudged:
            ctx.told(f"cannot tell whether anyone started it, so it keeps its merge record: {fid} "
                     f"({why})")  # fmt: skip
        what = f"{len(made.joined.features)} feature(s)"
    else:
        left = _leaving(ctx)
        place = _place(ctx)
        move_write.refuse_old_form(place)
        if ctx.run is not None:
            made = move_write.of_run(
                place, left.repo, left.tip, left.base, left.tops[0], _run_date(ctx), say
            )
        else:
            made = move_write.of_features(place, left.repo, left.tip, left.base, left.tops, say)
        what = f"{len([t for t in left.tops if t != REPO_DIR])} feature(s)"
    ctx.state["copy"], ctx.state["parent"] = made.sha, place.tip
    ctx.told(f"copied {what} for {place.name}: {made.sha[:12]}, not pushed yet")


@dataclass(frozen=True)
class _Leaving:
    """The placement branch that a move leaves for another one."""

    repo: Path
    tip: str
    base: str
    tops: tuple[str, ...]
    """The directories that go over as they are."""
    placement: str

    def place(self) -> move_write.Place:
        return move_write.Place(self.placement, self.repo, "", self.base, self.tip, "the source")


def _leaving(ctx: Ctx) -> _Leaving:
    if ctx.run is not None:
        own = _own_run(ctx)
        return _Leaving(own.checkout, own.tip, own.base, (own.top,), paths.STEALTH)
    tip = ctx.pinned()
    layout = move_back.reading(ctx.root, tip, "", ctx.root, paths.QUIET)
    move_back.refuse_unmovable(layout, ctx.to)
    tops = [layout.name_of(layout.place(fid)) for fid in layout.index.entries]
    if _tree(ctx.root, tip, f"{REPO_DIR}/"):
        tops.append(REPO_DIR)
    return _Leaving(ctx.root, tip, "", tuple(tops), paths.QUIET)


@dataclass(frozen=True)
class _OwnRun:
    """This workspace's own feature in its stealth tracking clone."""

    layout: Any
    checkout: Path
    tip: str
    base: str
    fid: str
    top: str
    """Its directory, below *base*."""


def _own_run(ctx: Ctx) -> _OwnRun:
    from fr.artifacts.layout import names_run
    from fr.placement import quiet, stealth
    from fr.run.model import RunStateError, validate_run_id

    space = stealth.stealth_space(ctx.root)
    wt = stealth.tracking_root(space)
    base = space.root.resolve().relative_to(wt.resolve()).as_posix()
    tip = _sha(wt, "HEAD")
    if tip is None:
        raise MoveError(f"fr placement move: the tracking clone {wt} holds no commit")
    layout = move_back.reading(wt, tip, base, ctx.root, paths.STEALTH)
    try:  # the layout reads `<month>/<name>` too; only a run id goes into commits and state
        validate_run_id(ctx.run or "")
    except RunStateError as e:
        raise MoveError(f"fr placement move: --run {ctx.run!r} is not a run id: {e}") from e
    fid = layout.feature_of_branch(quiet.branch_of(ctx.root) or "")
    # a run's id is what the layout files at its cursor: the name it serves it by, or the id a
    # run #2000's conversion filed under its feature's name had before (`names_run`)
    if fid is None or not any(
        names_run(layout, served, ctx.run, feature=fid)
        for served in layout.held("run", feature=fid)
    ):
        raise MoveError(f"fr placement move: run {ctx.run} is not in this workspace's feature")
    top = layout.name_of(layout.place(fid))
    ctx.state.setdefault("run_prefix", f"{base}/{top}")
    return _OwnRun(layout, wt, tip, base, fid, top)


def _run_date(ctx: Ctx) -> int:
    """The date of the one step that a run leaves stealth in, which the product shows already:
    when it merged, or of its branch's head. Refused where what merged cannot be told from the
    run's files of now: only the tracking repository's history tells it, and that is not
    published."""
    from fr.placement.merged import merged_features

    own = _own_run(ctx)
    found = merged_features(own.layout, ctx.root).get(own.fid)
    when, then = found.sha if found is not None else _sha(ctx.root, "HEAD") or "", own.tip
    if found is not None:
        sha, why = own.layout.frozen_commit(found, "spec")
        if sha is None:
            raise MoveError(
                f"fr placement move: {forms.plain(why or own.fid)}; nothing was written"
            )
        then = sha
    top = f"{own.base}/{own.top}/"
    now, was = (_tree(own.checkout, at, top) for at in (own.tip, then))
    merged = own.layout.bookkeeping(own.fid).merge_records.relative_to(own.layout.place(own.fid))
    record = {f"{top}{merged.as_posix()}"} if found is not None else set()
    needs = sorted(
        p.removeprefix(f"{own.base}/")
        for p in (now.keys() | was.keys()) - record
        if p.startswith(f"{top}{AFTER}/") or now.get(p) != was.get(p)
    )
    if needs:
        raise MoveError(
            f"fr placement move: refused: run {ctx.run} merged, and what was true at its merge is "
            f"told only by the history of {forms.few(needs)} in the tracking repository. fr does "
            "not publish that history, which may hold what was taken out since; the run stays "
            "under stealth, and nothing was written"
        )
    return refhistory.commit_times(ctx.root, [when])[when]


def _publish(ctx: Ctx) -> None:
    """Push the copy that was verified, and bring this clone's checkout of the branch up to it.
    The branch moved since the copy was built: it is built again on what the branch has now."""
    from fr.placement import quiet, stealth
    from fr.placement.quiet import fr_worktree_lock

    sha = str(ctx.state["copy"])
    place = _place(ctx)
    shared = quiet.worktree_path(ctx.root) if ctx.to == paths.QUIET else place.repo
    with fr_worktree_lock(shared) if (shared / ".git").exists() else nullcontext():
        if not move_write.published(place, sha, place.tip):
            if place.tip != ctx.state.get("parent"):
                raise _SourceMovedError(f"{place.name} moved since the copy: copying again")
            if _sha(place.repo, move_write.KEEP_REF) != sha:
                raise MoveError(
                    "fr placement move: the checkpoint does not match the verified copy; "
                    "check the saved move and its copy before retrying. Nothing was pushed"
                )
            if ctx.to == paths.STEALTH:
                _push_stealth(ctx, place, sha)
            else:
                _push_copy(ctx.root, sha)
            ctx.told(f"pushed to {place.name}: {sha[:12]}")
        if ctx.to == paths.STEALTH:
            stealth.sync(place.repo, ctx.tracking)
    if ctx.to == paths.QUIET:
        _git(ctx.root, "fetch", "--quiet", "--no-tags", "origin", quiet.FETCH_REFSPEC)
        quiet.ensure_worktree(ctx.root)
        with fr_worktree_lock(shared):
            quiet.fast_forward(ctx.root)
    ctx.state["published"] = sha
    ctx.save()
    _git(place.repo, "update-ref", "-d", move_write.KEEP_REF, check=False)  # the branch has it
    unconverted.clear()
    paths_cache_reset()


def _push_copy(root: Path, sha: str) -> None:
    """The copy as quiet's `fr` on origin, by one plain push (never forced, never gated)."""
    try:
        _git(root, "push", "--quiet", "origin", f"{sha}:{_FR_REF}")
    except MoveError as e:
        raise MoveError(f"{e}; nothing was switched, run the same command again") from e


def _push_stealth(ctx: Ctx, place: move_write.Place, sha: str) -> None:
    """The copy on the tracking branch, compare-and-swap. The privacy guard is held here, at the
    push: the push itself asks nothing."""
    from fr.placement import stealth
    from fr.triage.gitseam import GitError, push_ref_cas, push_verb

    stealth.check_privacy(ctx.tracking, stealth.origin_url(ctx.root), target_root=ctx.root)
    try:
        landed = push_ref_cas(place.repo, "origin", sha, place.ref, expected_old=place.tip or None)
    except GitError as e:
        raise MoveError(f"fr placement move: {place.name} {push_verb(e)} the copy: {str(e).strip()}"
                        ) from e  # fmt: skip
    if not landed:
        raise _SourceMovedError(f"{place.name} moved since the copy: copying again")


COPY_BRANCH: Final = "chore/fr-placement-move-to-repo"


def _asks(ctx: Ctx, kind: str) -> bool:
    """Whether `fr push` / `fr pr create` would ask for *kind* after this move: the move's own
    modes or the settings now (unreadable ones refuse those commands too). Under `ask` both
    record the approval in a run's journal, and a branch with none refuses (p4-r15)."""
    kept = ctx.gate.modes if ctx.gate is not None else ctx.state.get("git") or {}
    now = _modes_now(ctx.root)
    return now is None or "ask" in (kept.get(kind), now[kind])


def _pr_command(ctx: Ctx, branch: str, title: str, body: str, *, native: str | None = None) -> None:
    """Print how to open the PR of *branch*: `fr pr create` under `git.pr: auto`. Under ask
    the branch has no run to record an approval on, so *native* (a command that asks at the
    terminal), else the PR is left to the operator (p4-r15)."""
    path = state_path(ctx.root).parent / BODY_NAME
    path.write_text(body)
    if not _asks(ctx, "pr"):
        ctx.emit(f"open its PR:  git switch {branch} && fr pr create --title "
                 f"{json.dumps(title)} --body-file {path}")  # fmt: skip
        return
    if native is not None:
        ctx.emit(f"open its draft PR at a terminal, once the move has finished:  {native}")
        return
    default = ctx.default_ref().removeprefix("refs/remotes/origin/")
    ctx.emit(
        f"open its PR yourself, as a draft from {branch} into {default}: title "
        f"{json.dumps(title)}, body in {path}. `fr pr create` would refuse here: under "
        "git.pr: ask it records the approval in a run's journal, and this branch has no run"
    )


def _copy_repo(ctx: Ctx) -> None:
    root = ctx.root
    _git(root, "fetch", "--quiet", "--no-tags", "origin")
    back = ctx.back()
    flat = back.files
    if not flat:
        raise MoveError("fr placement move: nothing to copy (no merged feature found)")
    for fid in back.left:
        ctx.told(
            f"left in place: {fid} is not merged; its branch moves with "
            "`fr placement migrate-branch` (R28)"
        )
    tip = ctx.default_tip()
    refuse_foreign(flat, "the copy")
    existing = _sha(root, f"refs/heads/{COPY_BRANCH}")
    message = _fr_message(root, "chore(fr): move fr artifacts to the repo placement")
    if existing is None:
        new = _commit_tree(root, tip, [], flat, message, None)
        _git(root, "update-ref", f"refs/heads/{COPY_BRANCH}", new, _ZERO)
        existing = new
    else:
        got = _files(root, existing, keep=flat.__contains__)
        if got != flat:
            ours = ctx.state.get("copy_sha")
            if not ours or not _ok(root, "merge-base", "--is-ancestor", ours, existing):
                raise MoveError(
                    f"fr placement move: the branch {COPY_BRANCH} already exists and does not "
                    "hold this copy; delete it and retry"
                )
            # The source moved after this move's own copy (p7-r1): one more commit on the
            # same branch brings it level, dropping what the source no longer holds.
            at_tip = _tree(root, tip)
            stale = [
                p for p in _tree(root, existing) if not foreign(p) and p not in flat
                and p not in at_tip
            ]  # fmt: skip
            changed = {rel: v for rel, v in flat.items() if got.get(rel) != v}
            new = _commit_tree(root, existing, stale, changed, message, None)
            _git(root, "update-ref", f"refs/heads/{COPY_BRANCH}", new, existing)
            existing = new
    ctx.state["copy_sha"] = existing


def _offer_copy(ctx: Ctx, report: move_check.Report) -> None:
    """Push the branch for the product, which is the commit that was checked and no other."""
    sha, root = str(ctx.state["copy_sha"]), ctx.root
    if _sha(root, f"refs/heads/{COPY_BRANCH}") != sha:
        raise _SourceMovedError(f"{COPY_BRANCH} moved since the copy: copying again")
    _push_branch(root, COPY_BRANCH, ctx)
    ctx.emit(f"opened branch {COPY_BRANCH} (pushed to origin): it adds {report.files} fr file(s)")
    _pr_command(
        ctx,
        COPY_BRANCH,
        "chore(placement): bring fr's artifacts back to the repo placement",
        "Moves fr's artifacts back into the repository (`fr placement move --to repo`). "
        "Once this merges, re-run the move to switch the placement.\n",
    )


def _run_back(ctx: Ctx) -> dict[str, tuple[str, bytes]]:
    own = _own_run(ctx)
    files = move_back.files_at(own.checkout, own.tip, f"{own.base}/{own.top}")
    return move_back.feature_files(own.layout, own.fid, files).files


RUN_FILES: Final = "run_files"
"""The state key with what a run's move put on the workspace's branch."""


def _copy_run_back(ctx: Ctx) -> None:
    """The run's feature into this workspace's own tree, as one commit."""
    root = ctx.root
    written: list[str] = []
    back = _run_back(ctx)
    ctx.state[RUN_FILES] = sorted(back)
    for rel, (mode, data) in back.items():
        path = inside(root, rel)
        if path.is_file() and path.read_bytes() == data:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if mode == "100755":
            path.chmod(0o755)
        written.append(rel)
    if written:
        _git(root, "add", "--", *written)
        _git(root, "commit", "--quiet", "--no-verify", "-m",
             f"chore(fr): move run {ctx.run} out of stealth", "--", *written)  # fmt: skip


# --- verify -------------------------------------------------------------------------------


def _verify(ctx: Ctx) -> None:
    ctx.check_source("verify")
    root = ctx.root
    if ctx.to == paths.REPO:
        if ctx.run is not None:
            own = _own_run(ctx)
            report = move_check.run_to_product(root, own.layout, own.fid)
        else:
            layout = move_back.reading(root, ctx.pinned(), "", root, paths.QUIET)
            report = move_check.to_product(
                root, str(ctx.state["copy_sha"]), ctx.back().files, layout, root,
                ctx.default_ref(),
            )  # fmt: skip
    else:
        place, sha = _place(ctx), str(ctx.state["copy"])
        if _sha(place.repo, sha) is None:  # git cleaned it up, or the clone is another
            raise _SourceMovedError(f"the copy {sha[:12]} is not here any more: copying again")
        if ctx.source == paths.REPO:
            report = move_check.of_repo(
                root, ctx.pinned(), ctx.artifacts().files(), place, sha, str(ctx.state["parent"])
            )
        else:
            left = _leaving(ctx)
            report = move_check.of_features(
                root, left.place(), left.tip, place, sha, left.tops, str(ctx.state["parent"]),
                once=ctx.run is not None,
            )  # fmt: skip
    for line in report.told:
        ctx.told(line)
    ctx.emit(f"verified: {report.files} file(s), the fold and the validation report agree")
    if ctx.to == paths.REPO and ctx.run is None:
        _offer_copy(ctx, report)


# --- switch -------------------------------------------------------------------------------

_QUIET_LINE: Final = re.compile(r"(?m)^placement: quiet$")


def _switch_text(root: Path, ref: str, rel: str) -> str | None:
    out = _git(root, "show", f"{ref}:{rel}", check=False)
    return out.decode() if out else None


def _settle_switch(
    root: Path, rewrite: Callable[[str | None], str | None], subject: str, to: str
) -> None:
    """Make the switch say what *rewrite* wants, on `fr-config` and in step on `fr` (S1 R5,
    R6), then push both. Idempotent mid-step (review p7-r2): the decision reads the LOCAL
    branches (`fr-config` first, then `fr`, each fast-forwarded to origin first), so a
    switch commit made by a run killed before its push is found and pushed, never
    committed a second time, and a run killed between the two writes finishes the second."""
    from fr.placement import quiet

    for spec in (quiet.CONFIG_FETCH_REFSPEC, quiet.FETCH_REFSPEC):
        _git(root, "fetch", "--quiet", "--no-tags", "origin", spec, check=False)
    quiet.ensure_worktree(root)
    quiet.fast_forward(root)
    quiet.ensure_config_worktree(root)
    current = _switch_text(root, f"refs/heads/{quiet.CONFIG_BRANCH}", paths.SWITCH_SETTINGS)
    if current is None:
        current = _switch_text(root, _FR_REF, paths.LEGACY_SWITCH_SETTINGS)
    text = rewrite(current)
    if text is None:
        text = current
    url = None
    if text is not None:
        url = quiet.write_switch(
            root, text, _fr_message(root, subject), push=lambda r, b: _push_branch(r, b)
        )
    paths_cache_reset()
    if url is not None:
        from fr.config.change import describe

        # spec §B, decision p2-config-changes-by-pr: an existing fr-config changes by review
        raise _PausedError(
            f"paused: {describe(url)} to change the switch on `{quiet.CONFIG_BRANCH}`; merge it, "
            f"then re-run `fr placement move --to {to}` to finish"
        )


def _to_quiet(text: str | None) -> str | None:
    """The switch saying quiet: *text* with its placement line set to quiet and every other
    key kept (review p4-r1), the commented defaults when there is none, or None when *text*
    already says quiet."""
    from fr.settings.render import render_init

    if text is not None and _QUIET_LINE.search(text):
        return None
    return render_init("quiet") if text is None else _with_quiet(text)


_LIVE_PLACEMENT: Final = re.compile(r"(?m)^placement:.*$")
_COMMENTED_PLACEMENT: Final = re.compile(r"(?m)^#placement: repo$")


def _with_quiet(text: str) -> str:
    """*text* naming `placement: quiet` in place of its live (or commented-default) placement
    line, or with the line appended when it names none."""
    for pattern in (_LIVE_PLACEMENT, _COMMENTED_PLACEMENT):
        if pattern.search(text):
            return pattern.sub("placement: quiet", text, count=1)
    return f"{text}{'' if not text or text.endswith(chr(10)) else chr(10)}placement: quiet\n"


def carried_switch(text: str | None) -> str:
    """The switch the move creates `fr-config` with: the product's `.fr/settings.yaml`
    *text* with placement quiet and every other key kept (R43a, review p4-r1), checked as
    every switch reader checks it. Raises `MoveError` when it is no valid quiet switch."""
    from fr.placement import quiet
    from fr.settings import SettingsError

    switch = _to_quiet(text) or text
    assert switch is not None
    try:
        parsed = quiet.parse_switch_text(switch, source=f"{SETTINGS_REL} (carried)")
    except SettingsError as e:
        parsed, problem = None, str(e)
    else:
        problem = "it names no quiet placement"
    if parsed is not None and parsed[0].forge.report_comment == "on":
        parsed, problem = None, "forge.report_comment: on is refused under quiet (R22)"
    if parsed is None:
        raise MoveError(
            f"fr placement move: refused: the product's {SETTINGS_REL} cannot become the quiet "
            f"switch ({problem}); fix it on the default branch first (nothing was switched)"
        )
    return switch


def _to_repo(text: str | None) -> str | None:
    return _QUIET_LINE.sub("placement: repo", text) if text and _QUIET_LINE.search(text) else None


def live_quiet_features(root: Path) -> list[str]:
    """The quiet features that some branch is still working on (review p7-r6). A spec nobody
    started is no branch's: it goes over as it is."""
    from fr.placement.merged import merged_features

    layout = move_back.reading(root, _quiet_tip(root), "", root, paths.QUIET)
    open_now = merged_features(layout, root).unmerged
    return sorted(fid for fid in open_now if move_back.is_live(layout, fid))


def refuse_live_quiet(root: Path) -> None:
    """A quiet-to-stealth move refuses while any quiet feature is unmerged (review p7-r6):
    once the switch says repo, `fr placement migrate-branch` would carry that live branch's
    artifacts into its product branch, and R24 lets no fr file reach a stealth target."""
    live = live_quiet_features(root)
    if live:
        raise MoveError(
            "fr placement move --to stealth: refused while a quiet feature is not merged "
            f"({', '.join(live)}): a live branch cannot follow the repo into stealth (R24). "
            "Merge or abandon each, then run the move again"
        )


CARRIED: Final = "config_carried"
"""The state key holding the product's `.fr/` files the move carried to `fr-config` (R43a):
what the remove step deletes from the product besides the artifact trees."""


def _config_files(ctx: Ctx) -> dict[str, tuple[str, bytes]]:
    """Every configuration file of the product at the copied commit that quiet keeps on
    `fr-config` (`fr.config.migrate.quiet_carries`), keyed by its repo path `.fr/<name>`."""
    from fr.config.migrate import quiet_carries
    from fr.config.space import SPACE_DIR

    top = f"{SPACE_DIR}/"
    got = _files(ctx.root, ctx.pinned(), top)
    return {p: v for p, v in got.items() if quiet_carries(p.removeprefix(top))}


SETTINGS_REL: Final = paths.SWITCH_SETTINGS
"""The product's settings file: the move carries it to `fr-config` as the switch (R43a)."""


def _product_settings(ctx: Ctx) -> str | None:
    """The product's `.fr/settings.yaml` at the copied commit, or None when it has none."""
    got = _files(ctx.root, ctx.pinned(), keep=SETTINGS_REL.__eq__)
    if SETTINGS_REL not in got:
        return None
    try:
        return got[SETTINGS_REL][1].decode()
    except UnicodeDecodeError:
        raise MoveError(
            f"fr placement move: refused: {SETTINGS_REL} is not UTF-8 text (nothing was switched)"
        ) from None


KEEP_CONFIG_FLAG: Final = "--keep-config-from-branch"


KEPT_CONFIG: Final = "config_kept"
"""The state key holding the reviewed tip and the foreign files kept at it (l-security-r2)."""


def _foreign_config(ctx: Ctx) -> tuple[str | None, dict[str, str]]:
    """An existing `fr-config`'s tip and the files on it the move does not carry there,
    path -> `<mode> <blob>` (l-security-r2); `(None, {})` when the branch does not exist.
    The move compares only what it carries, so these would stay on the branch unreviewed,
    and protecting the branch afterwards would make them trusted configuration. The
    branch's `.fr/settings.yaml` counts as carried only when the move writes the switch
    and the branch's copy says the same, its placement aside."""
    from fr.config.migrate import QuietWriter
    from fr.config.space import _commit

    writer = QuietWriter(ctx.root)
    writer.fetch()
    tip = _commit(ctx.root, paths.SWITCH_REF) if writer.exists() else None
    if tip is None:
        return None, {}
    carried = set(_config_files(ctx))
    product_settings = _product_settings(ctx)
    if product_settings is not None:
        branch = writer.tip(SETTINGS_REL)
        if branch is not None and (_to_quiet(branch) or branch) == carried_switch(product_settings):
            carried.add(SETTINGS_REL)
    tree = _tree(ctx.root, tip)
    return tip, {p: f"{mode} {blob}" for p, (mode, blob) in tree.items() if p not in carried}


def _check_foreign_config(ctx: Ctx) -> None:
    """Refuse, naming each file, while an existing `fr-config` holds files the move does not
    carry, unless the operator reviewed them: `--keep-config-from-branch <sha>` names the tip
    reviewed, and the files at it are recorded. A later check (the carry step, a resumed
    move) accepts only the same files with the same bytes; anything else refuses, naming
    the reviewed tip and the current one (l-security-r2)."""
    tip, foreign = _foreign_config(ctx)
    if not foreign:
        return
    listed = "\n  ".join(sorted(foreign))
    recorded = ctx.state.get(KEPT_CONFIG)
    if isinstance(recorded, dict) and recorded.get("files") == foreign:
        ctx.emit(
            f"kept on fr-config, reviewed by the operator at {recorded.get('tip')}:\n  {listed}"
        )
        return
    if ctx.keep_config != tip:
        reviewed = ctx.keep_config or (recorded.get("tip") if isinstance(recorded, dict) else None)
        if reviewed is None:
            raise MoveError(
                "fr placement move: refused: fr-config already exists and holds files the "
                "product does not. The move would keep them unreviewed, and protecting "
                "fr-config would then trust them. Review each one on origin/fr-config at "
                f"{tip}, then delete it there or re-run with {KEEP_CONFIG_FLAG} {tip} to keep "
                f"it. Nothing was switched:\n  {listed}"
            )
        raise MoveError(
            f"fr placement move: refused: you reviewed fr-config at {reviewed}, and it is now "
            f"at {tip} with other files beyond the product's. Review them again, then re-run "
            f"with {KEEP_CONFIG_FLAG} {tip}. Nothing was switched:\n  {listed}"
        )
    ctx.state[KEPT_CONFIG] = {"tip": tip, "files": foreign}
    ctx.emit(f"kept on fr-config, reviewed by the operator at {tip}:\n  {listed}")


def _carry_config(ctx: Ctx) -> None:
    """Create `fr-config` holding the switch and every configuration file in one orphan
    commit (spec 2026-12-09-quiet-cutover R43a): no pull request, since the branch has no
    rule yet. When it exists, a file it lacks or holds with other bytes goes through a
    change PR (R21) and the move pauses before the switch. Records what it carried."""
    from fr.config import migrate
    from fr.config.space import SPACE_DIR, quiet_config_space

    root = ctx.root
    found = _config_files(ctx)
    top = f"{SPACE_DIR}/"
    texts: dict[str, str] = {}
    for rel, (_, data) in found.items():
        try:
            texts[rel.removeprefix(top)] = data.decode()
        except UnicodeDecodeError:
            raise MoveError(
                f"fr placement move: refused: {rel} is not UTF-8 text, and fr carries "
                "configuration to `fr-config` as text (nothing was switched)"
            ) from None
    executable = {rel.removeprefix(top) for rel, (mode, _) in found.items() if mode == "100755"}
    writer = migrate.QuietWriter(root)
    product_settings = _product_settings(ctx)
    switch = carried_switch(product_settings)
    created = migrate.create_quiet_space(
        writer,
        quiet_config_space(root),
        switch,
        texts,
        message=_fr_message(root, f"chore(fr): create {top} ({len(texts) + 1} files)"),
        executable=executable,
    )
    ctx.state[CARRIED] = sorted({*found, *([SETTINGS_REL] if product_settings is not None else [])})
    if created:
        ctx.emit(f"created fr-config: the switch and {len(texts)} configuration file(s)")
        return
    _check_foreign_config(ctx)  # again: the branch may have moved since the move started
    urls: list[Opened] = []
    tip = writer.tip(SETTINGS_REL)
    # A switch that differs only in its placement is the switch step's to change.
    if product_settings is not None and (None if tip is None else _to_quiet(tip) or tip) != switch:
        message = _fr_message(root, f"chore(fr): carry {SETTINGS_REL} to fr-config")
        urls.append(writer.propose(SETTINGS_REL, switch, message))
    for name, text in sorted(texts.items()):
        rel = f"{top}{name}"
        if writer.tip(rel) != text:
            message = _fr_message(root, f"chore(fr): carry {rel} to fr-config")
            urls.append(writer.propose(rel, text, message, executable=name in executable))
    if urls:
        from fr.config.change import describe

        raise _PausedError(
            f"paused: {', '.join(describe(u) for u in urls)} to change `fr-config`; merge "
            f"{'it' if len(urls) == 1 else 'them'}, then re-run `fr placement move --to "
            f"{ctx.to}` to finish"
        )


def _switched(ctx: Ctx) -> bool:
    """Whether the copy is published and the repository reads it already: a move to quiet that
    stopped after its switch took effect. What the product's default branch got since is no part
    of the copy, and a second one could not change what was written once: the remove step leaves
    it there, and names it."""
    return ctx.to == paths.QUIET and "published" in ctx.state and _current(ctx.root) == paths.QUIET


def _switch(ctx: Ctx) -> None:
    """Publish the copy, then make the destination the placement. In this order: a reader asks
    the placement branch from the moment the switch says quiet."""
    from fr.placement import quiet

    root = ctx.root
    if ctx.run is not None:
        if ctx.to == paths.QUIET:
            _publish(ctx)
        record_placement(root, ctx.to, None)
        ctx.emit(f"this workspace's run {ctx.run} is now under placement {ctx.to}")
        return
    if not _switched(ctx):
        ctx.check_source("switch")
        if ctx.source == paths.QUIET and ctx.to == paths.STEALTH:
            refuse_live_quiet(root)  # asked again before the switch: this one keeps it unpushed
        if ctx.to != paths.REPO:
            _publish(ctx)
    if ctx.to == paths.QUIET:
        if ctx.source == paths.REPO:
            _carry_config(ctx)
        _settle_switch(
            root, _to_quiet, "chore(fr): switch this repo to the quiet placement", ctx.to
        )
        ctx.emit(f"switched: {quiet.SWITCH_SOURCE} says placement: quiet")
        return
    if ctx.to == paths.REPO:
        _git(root, "fetch", "--quiet", "--no-tags", "origin")
        flat = {p: data for p, (_, data) in ctx.back().files.items()}
        landed = {
            p: d for p, (_, d) in _files(root, ctx.default_ref(), keep=flat.__contains__).items()
        }
        if landed != flat:
            raise _PausedError(
                f"paused: {COPY_BRANCH} has not landed on the default branch yet; merge its PR, "
                "then re-run `fr placement move --to repo` to switch"
            )
    if ctx.source == paths.QUIET:
        if ctx.to == paths.STEALTH:
            refuse_live_quiet(root)
        _settle_switch(
            root, _to_repo, "chore(fr): switch this repo back to the repo placement", ctx.to
        )
        ctx.emit(
            f"switched: {quiet.SWITCH_SOURCE} says placement: repo (a new commit; nothing forced)"
        )
    if ctx.to == paths.STEALTH:
        from fr.placement.stealth import command_ref

        ctx.emit(
            f"stealth is chosen per run (R24): start each run with `fr isolation up --stealth "
            f"{command_ref(ctx.tracking.text)} --branch <branch>`"
        )


# --- remove -------------------------------------------------------------------------------


def _expected_config(ctx: Ctx) -> dict[str, tuple[str, bytes]]:
    expected = _config_files(ctx)
    settings = _product_settings(ctx)
    if settings is not None:
        expected[SETTINGS_REL] = ("100644", carried_switch(settings).encode())
    return expected


def _verify_carried(ctx: Ctx) -> None:
    """The switch may have happened in an earlier invocation. Check the pinned product's
    files against a fresh fetch, not the checkpoint's claim or a stale tracking ref."""
    expected = _expected_config(ctx)
    if ctx.state.get(CARRIED) != sorted(expected):
        raise MoveError("fr placement move: the checkpoint disagrees with the files for fr-config")
    _check_remote_config(ctx.root, expected)


def _check_remote_config(root: Path, expected: dict[str, tuple[str, bytes]]) -> str:
    from fr.placement import quiet

    _git(root, "fetch", "--quiet", "--no-tags", "origin", quiet.CONFIG_FETCH_REFSPEC)
    tip = _sha(root, paths.SWITCH_REF)
    if tip is None:
        raise MoveError("fr placement move: fr-config disappeared")
    held = _files(root, tip, keep=lambda p: p == SETTINGS_REL or p in expected)
    wrong = [p for p, file in expected.items() if held.get(p) != file]
    if SETTINGS_REL not in expected:
        try:
            switch = held[SETTINGS_REL][1].decode() if SETTINGS_REL in held else ""
        except UnicodeDecodeError as e:
            raise MoveError(f"fr placement move: fr-config:{SETTINGS_REL} is not UTF-8") from e
        if quiet.parse_switch_text(switch, source=f"fr-config:{SETTINGS_REL}") is None:
            wrong.append(SETTINGS_REL)
    if wrong:
        raise MoveError(
            f"fr placement move: fr-config no longer holds the expected {forms.few(wrong)}; "
            "restore it by reviewed change before retrying removal"
        )
    return tip


_REMOVAL: Final = "chore/fr-placement-move-to-quiet"


def _removal_refs(root: Path, default: str) -> dict[str, str]:
    """The live default branch and all refs on which a removal draft depends."""
    refs = {f"refs/heads/{b}" for b in (default, _REMOVAL, "fr", "fr-config")}
    listing = _git(root, "ls-remote", "--symref", "origin", "HEAD", *sorted(refs))
    lines = listing.decode().splitlines()
    if f"ref: refs/heads/{default}\tHEAD" not in lines:
        raise MoveError("removal-pr-changed: the remote default branch changed")
    found = {name: sha for sha, name in (line.split("\t") for line in lines) if name in refs}
    if found.keys() != refs:
        raise MoveError("removal-pr-changed: a required branch is absent")
    return found


def open_removal_pr(root: Path, target: str) -> str:
    """The opt-in second invocation of a quiet move. No run journal: ask on the terminal
    as for the move's push. Never create from a branch that merely has the right name."""
    from fr.ghclient import UnsupportedForgeOperation
    from fr.git_policy.writer import RemoteWrite, RemoteWriteRefused
    from fr.hostclient import FORGE_ERRORS, client_for_remote
    from fr.placement import quiet

    repo, _, sha = target.partition("@")
    if not re.fullmatch("[0-9a-f]{40}", sha) or repo != _origin_slug(root):
        raise MoveError("removal-pr-target: expected the origin repository and removal SHA")
    ctx = Ctx(root, paths.QUIET, paths.REPO, {}, print)
    default = ctx.default_ref().removeprefix("refs/remotes/origin/")
    before = _removal_refs(root, default)
    tip = before[f"refs/heads/{default}"]
    if before[f"refs/heads/{_REMOVAL}"] != sha:
        raise MoveError("removal-pr-changed: the remote removal branch changed")
    if _sha(root, f"refs/heads/{_REMOVAL}") != sha:
        raise MoveError("removal-pr-changed: the local removal branch changed")
    if _sha(root, "HEAD") != tip:
        raise MoveError("removal-pr-changed: HEAD is not the remote default tip")
    if ctx.default_tip() != tip:
        raise MoveError("removal-pr-changed: the default tracking ref is stale")
    if _sha(root, _FR_REF) != before[_FR_REF]:
        raise MoveError("removal-pr-changed: local fr differs from origin/fr")
    if state_path(root).exists():
        raise MoveError("removal-pr-changed: the placement move is unfinished")
    if dirty_workspaces(root):
        raise MoveError("removal-pr-changed: a workspace is dirty")
    parents = _git(root, "rev-list", "--parents", "-n", "1", sha).decode().split()
    if len(parents) != 2 or not _ok(root, "merge-base", "--is-ancestor", parents[1], tip):
        raise MoveError("removal-pr-changed: unexpected removal parent")
    ctx.state["source_sha"] = parents[1]
    expected = _expected_config(ctx)
    removed = {*ctx.artifacts().source_paths(), *expected}
    parent = _tree(root, ctx.pinned())
    current = parent if ctx.pinned() == tip else _tree(root, tip)
    if (
        not removed
        or any(p not in parent or parent[p] != current.get(p) for p in removed)
        or {p: v for p, v in parent.items() if p not in removed} != _tree(root, sha)
        or _late(ctx, tip).every
    ):
        raise MoveError("removal-pr-changed: unexpected removal delta")
    if _check_remote_config(root, expected) != before[quiet.CONFIG_REF]:
        raise MoveError("removal-pr-changed: configuration moved")
    gate = _move_gate(ctx)
    url = _git(root, "config", "--get", "remote.origin.url").decode().strip()
    refused: tuple[type[Exception], ...] = (*FORGE_ERRORS, UnsupportedForgeOperation)
    try:
        client = client_for_remote(url, root)
        found = client.open_pr_in_repo(repo, _REMOVAL)
        if found is not None:
            view = client.pr_view(repo, int(found["number"]))
            if view.get("base_ref") != default or view.get("head_oid") != sha:
                raise MoveError("removal-pr-changed: another removal PR is already open")
            return str(found["url"])
        gate.approve([RemoteWrite("pr", _REMOVAL)])
        if (
            _origin_slug(root) != repo
            or _removal_refs(root, default) != before
            or client.open_pr_in_repo(repo, _REMOVAL) is not None
        ):
            raise MoveError("removal-pr-changed: the remote changed; review it before retrying")
        made = client.create_pr(
            repo,
            head=_REMOVAL,
            base=default,
            draft=True,
            title="chore(placement): remove files moved to quiet",
            body="Remove the files copied to quiet. Earlier commits retain them.",
        )
    except RemoteWriteRefused as e:
        raise MoveError("removal-pr-approval: approve this draft at a terminal") from e
    except refused as e:
        from fr._hosts import forge_cause

        raise MoveError(
            f"removal-pr-refused: cannot read or open the removal draft: {forge_cause(e)}"
        ) from e
    return str(made["url"])


def _remove(ctx: Ctx) -> None:
    root = ctx.root
    if ctx.run is not None:
        _remove_run(ctx)
        return
    if ctx.source == paths.QUIET:
        ctx.emit(
            "nothing removed: origin/fr is append-only (R23), and git history still holds "
            "the moved files there"
        )
        return
    _git(root, "fetch", "--quiet", "--no-tags", "origin", check=False)
    branch = f"chore/fr-placement-move-to-{ctx.to}"
    ref = ctx.default_ref()
    tip = _sha(root, ref)
    if tip is None:
        raise MoveError("fr placement move: the default ref names no commit")
    at_tip, late = _tree(root, tip), _late(ctx, tip)
    gone = sorted({*ctx.artifacts().source_paths(), *ctx.state.get(CARRIED, []), *late.moved})
    gone = [p for p in gone if p not in late.every]
    _tell_late(ctx, late)
    if ctx.to == paths.QUIET:
        _verify_carried(ctx)
    existing = old = _sha(root, f"refs/heads/{branch}")
    if existing is not None and _ok(root, "merge-base", "--is-ancestor", existing, tip):
        existing = None  # an earlier move's, which merged
    if existing is None:
        present = [p for p in gone if p in at_tip]
        subject = f"chore(placement): remove fr's artifacts (moved to placement {ctx.to})"
        new = _commit_tree(root, tip, present, {}, subject, None)
        _git(root, "update-ref", f"refs/heads/{branch}", new, old or _ZERO)
        existing = new
    elif set(gone) & set(_tree(root, existing)):
        raise MoveError(
            f"fr placement move: the branch {branch} already exists and still holds fr files; "
            "delete it and retry"
        )
    _push_branch(root, branch, ctx)
    default = ref.rsplit("/", 1)[-1]
    slug = _origin_slug(root) if ctx.to == paths.QUIET and ctx.source == paths.REPO else None
    native = f"fr placement move --to quiet --open-removal-pr {slug}@{existing}" if slug else None
    ctx.emit(
        f"opened branch {branch} (pushed to origin): it deletes {len(gone)} fr file(s) from "
        f"{default}. Nothing was pushed to {default}, and no PR was opened."
    )
    ctx.emit(
        "git history still holds the removed files: they stay readable in every earlier "
        f"commit of {default}"
    )
    _pr_command(
        ctx,
        branch,
        f"chore(placement): remove fr's artifacts (moved to placement {ctx.to})",
        f"Removes fr's artifacts from the default branch: they now live under placement "
        f"{ctx.to} (`fr placement move`). Git history still holds them.\n",
        native=native,
    )


@dataclass(frozen=True)
class _Late:
    """What the default branch has and the copy has not."""

    artifacts: tuple[str, ...]
    config: tuple[str, ...]
    moved: tuple[str, ...]
    """Files that are in the copy, and only went to another path since (an archive)."""

    @property
    def every(self) -> frozenset[str]:
        return frozenset({*self.artifacts, *self.config})


def _late(ctx: Ctx, tip: str) -> _Late:
    """Every path that belongs to the placement at *tip*, the default branch now, compared with
    the commit that was copied."""
    from fr.config.migrate import quiet_carries
    from fr.config.space import SPACE_DIR

    top = f"{SPACE_DIR}/"

    def live(path: str) -> str:
        return move_paths.live_path(paths.from_old_root(path) or path)

    at_tip, copied = _tree(ctx.root, tip), _tree(ctx.root, ctx.pinned())
    carried = {*ctx.artifacts().source_paths()}
    known = {(live(p), copied[p]) for p in carried if p in copied}
    artifacts: list[str] = []
    moved: list[str] = []
    config: list[str] = []
    for path, entry in sorted(at_tip.items()):
        if entry == copied.get(path):
            continue
        if path in carried or not foreign(path):
            if path.rpartition("/")[2] != ".gitkeep":
                (moved if (live(path), entry) in known else artifacts).append(path)
        elif path in ctx.state.get(CARRIED, ()) or (
            CARRIED in ctx.state
            and path.startswith(top)
            and (path == SETTINGS_REL or quiet_carries(path.removeprefix(top)))
        ):
            config.append(path)
    return _Late(tuple(artifacts), tuple(config), tuple(moved))


CARRY_BRANCH: Final = "chore/carry-late-artifacts"


def carry_commands(copied: str, ref: str, rels: Sequence[str]) -> list[str] | None:
    """What carries *rels*, which the default branch *ref* got after *copied* was: run in a new
    workspace, one after another. The branch starts again at the commit that was copied, so that
    they are its own change, which `fr placement migrate-branch` takes; then it takes them off
    *ref*, and its pull request merges both. A name is a path, never a pattern
    (`--literal-pathspecs`). None when a name cannot be copied to a shell."""
    if not all(rel.isprintable() for rel in rels):
        return None
    tip, names = shlex.quote(ref.removeprefix("refs/remotes/")), shlex.join(rels)
    return [
        f"git reset -q --hard {copied[:12]}",
        f"git --literal-pathspecs checkout {tip} -- {names}",
        'git commit -qm "chore(fr): artifacts that came after the move"',
        "fr placement migrate-branch",
        f"git merge -q --no-edit {tip}",
        f"git --literal-pathspecs rm -q -- {names}",
        'git commit -qm "chore(fr): remove artifacts that were carried"',
    ]


def _tell_late(ctx: Ctx, late: _Late) -> None:
    from fr.placement.quiet import CONFIG_BRANCH

    if late.config:
        ctx.told(
            f"not removed: {', '.join(late.config)} came to the default branch, or changed there, "
            f"after the copy, and `{CONFIG_BRANCH}` does not have it: bring the change there by a "
            "pull request to that branch, then delete the file from the default branch"
        )
    if not late.artifacts:
        return
    unread = ". Nothing reads it there now" if ctx.to == paths.QUIET else ""
    ctx.told(
        f"not removed: {', '.join(late.artifacts)} came to the default branch, or changed there, "
        f"after the copy, which does not have it{unread}"
    )
    if ctx.to != paths.QUIET:
        ctx.told(
            f"to carry it: once the pull request below is merged, run {resume.command(ctx.state)} "
            "again. A change of a file that was copied is refused then; that one is for a stealth "
            "run of its own"
        )
        return
    steps = carry_commands(ctx.pinned(), ctx.default_ref(), late.artifacts)
    if steps is None:
        ctx.told("to carry it: give each of these files a printable name first")
        return
    journal = (
        " The branch has no run: under git.push or git.pr: ask, first record the work with "
        "`fr journal add --scope debug`, where both record the approval"
        if _asks(ctx, "push") or _asks(ctx, "pr")
        else ""
    )
    ctx.emit(
        f"to carry it: `fr isolation up --branch {CARRY_BRANCH}`, then in that workspace:\n  "
        + "\n  ".join(steps)
        + f"\nand open its pull request with `fr push` and `fr pr create`.{journal} A change of "
        "a file that was copied is kept in that branch's feature, and the command says where"
    )


def _refuse_unheld(ctx: Ctx, tracking: str) -> None:
    """Refuse to take the run off the tracking repository while its destination does not hold it:
    the workspace may have been made again since the copy, its branch too."""
    if ctx.to == paths.QUIET:
        place, sha = _place(ctx), str(ctx.state.get("copy") or "")
        lost = [] if sha and move_write.published(place, sha, place.tip) else [place.name]
    else:
        lost = sorted(set(ctx.state.get(RUN_FILES, ())) - _tree(ctx.root, "HEAD").keys())
    if lost:
        raise MoveError(
            f"fr placement move: run {ctx.run} is still in {tracking}, and where it was copied to "
            f"does not have it any more ({forms.few(lost)}): bring the commit back that has it; "
            "nothing was removed"
        )


def _remove_run(ctx: Ctx) -> None:
    from fr.placement import stealth

    ref = stealth.parse_ref(ctx.state["tracking"])
    wt = stealth.worktree_path(ctx.root, ref)
    prefix = ctx.state.get("run_prefix")
    if not prefix:
        return
    present = list(_tree(wt, "HEAD", f"{prefix}/"))
    if not present:
        return
    _refuse_unheld(ctx, ref.shown)
    files = [inside(wt, p) for p in present if p.startswith(f"{prefix}/")]
    for f in files:
        f.unlink(missing_ok=True)
    outcome = stealth.commit_and_push(
        ref,
        wt,
        files,
        _fr_message(ctx.root, f"chore(fr): run {ctx.run} moved out of stealth"),
        stealth.plain_commit,
        target_remote=stealth.origin_url(ctx.root),
        target_root=ctx.root,
    )
    if not (outcome.committed or outcome.unchanged):
        raise MoveError(f"fr placement move: {outcome.reason}")
    ctx.emit(f"removed {prefix}/ from {ref.shown}; its history still holds the run")


# --- the steps, as data ---------------------------------------------------------------------


def _copy(ctx: Ctx) -> None:
    if ctx.to != paths.REPO:
        _copy_or_published(ctx)
    elif ctx.run is not None:
        _copy_run_back(ctx)
    else:
        _copy_repo(ctx)
    if ctx.run is None:
        ctx.state["source_print"] = ctx.print_of(ctx.pinned())  # verify and switch compare
    if ctx.run is None and ctx.source == paths.REPO:
        for name in carrying_branches(ctx.root, ctx.default_ref()):
            ctx.told(
                f"carry {name}: it changes fr artifacts; run `fr placement migrate-branch` in "
                "its workspace once the move is done (R28)"
            )


def carrying_branches(root: Path, ref: str) -> list[str]:
    """Every branch of origin (as last fetched) whose diff against the default ref *ref*
    adds or changes a path below an artifact tree, under either root name (spec
    2026-12-09-quiet-cutover R46): the branches `fr placement migrate-branch` must carry.
    fr's own branches (`fr`, `fr-config`, its change and move branches) are not listed."""
    default = ref.rsplit("/", 1)[-1]
    own = {"HEAD", default, *_QUIET_BRANCHES, COPY_BRANCH}
    found: list[str] = []
    listed = _git(root, "for-each-ref", "--format=%(refname)", "refs/remotes/origin/")
    for full in sorted(listed.decode().split()):
        name = full.removeprefix("refs/remotes/origin/")
        if name in own or name.startswith(
            ("fr-config-change/", "fr-config-proposal/", "chore/fr-placement-move-")
        ):
            continue
        out = _git(root, "diff", "--name-only", "--no-renames", "--diff-filter=d",
                   f"{ref}...{full}", check=False)  # fmt: skip
        if any(paths.placement_bound(n) for n in out.decode().splitlines()):
            found.append(name)
    return found


STEP_FUNCS: dict[str, Callable[[Ctx], None]] = {
    "copy": _copy,
    "verify": _verify,
    "switch": _switch,
    "remove": _remove,
}


def _current(root: Path) -> str:
    from fr.artifacts.paths import _marker_placement
    from fr.placement.quiet import read_switch

    if _marker_placement(root) == paths.STEALTH:
        return paths.STEALTH
    return paths.QUIET if read_switch(root) is not None else paths.REPO


def _refuse_foreign_fr_branch(root: Path) -> None:
    """Review pr1431-r8: a move to quiet adopts an existing `origin/fr` as the parent of
    its commits, so one that is not fr's own (`quiet.fr_branch_problem`: by its tree and its
    history, not by a root `settings.yaml`) refuses, naming why."""
    from fr.placement import quiet

    remote = _remote_branch(root, "fr")
    if remote is None:
        return
    _git(root, "fetch", "--quiet", "--no-tags", "origin", quiet.FETCH_REFSPEC)
    quiet._CACHE.clear()
    if (problem := quiet.fr_branch_problem(root)) is not None:
        raise MoveError(
            f"fr placement move --to quiet: origin/fr ({remote[:12]}) exists and is not an fr "
            f"switch branch ({problem}), and quiet keeps its artifacts on a branch named "
            "`fr`. Rename or remove that branch on origin first; nothing was written"
        )


def _start(
    root: Path, to: str, tracking: str | None, run: str | None, emit: Callable[[str], None]
) -> Ctx | None:
    """A fresh move's context, or None when there is nothing to move."""
    from fr.placement import stealth

    current = _current(root)
    if run is not None:
        if current != paths.STEALTH:
            raise MoveError(
                "fr placement move --run: run it in the stealth workspace whose run it moves"
            )
        if to not in (paths.REPO, paths.QUIET):
            raise MoveError(
                "fr placement move --run moves a stealth run to repo or quiet (moving a run "
                "between tracking repos is a non-goal)"
            )
        from fr.placement import quiet

        repo_now = paths.QUIET if quiet.read_switch(root) is not None else paths.REPO
        if repo_now != to:
            raise MoveError(
                f"fr placement move --run: this repo's placement is {repo_now}, so its run "
                f"moves to {repo_now}, not {to}"
            )
        found = stealth.marker_tracking(root)
        assert found is not None
        state: dict[str, Any] = {
            "to": to,
            "from": paths.STEALTH,
            "run": run,
            "tracking": found[0].text,
            "workspace": resume.workspace(root),
            "branch": quiet.branch_of(root),
            "done": [],
            "layout": forms.CLEAN,
            "started": datetime.now(UTC).isoformat(),
        }
        return Ctx(root, to, paths.STEALTH, state, emit, found[0], run)
    if current == paths.STEALTH:
        raise MoveError(
            "fr placement move: this is a stealth workspace; move its run with --run <id>"
        )
    if current == to:
        emit(f"already at placement {to}: nothing to move")
        return None
    if to == paths.STEALTH and not tracking:
        raise MoveError("fr placement move --to stealth needs --tracking <repo>@<branch>")
    if to != paths.STEALTH and tracking:
        raise MoveError("--tracking names the stealth tracking repo; it goes with --to stealth")
    ref = stealth.parse_ref(tracking) if tracking else None
    if to == paths.STEALTH and current == paths.QUIET:
        refuse_live_quiet(root)  # before any state is written: nothing is in progress
    if to == paths.QUIET and current == paths.REPO:
        from fr.placement.quiet import _has_origin

        if not _has_origin(root):
            raise MoveError("fr placement move --to quiet: this repository has no `origin`")
        _refuse_foreign_fr_branch(root)
    state = {
        "to": to,
        "from": current,
        "run": None,
        "tracking": tracking,
        "done": [],
        "layout": forms.CLEAN,
        "started": datetime.now(UTC).isoformat(),
    }
    return Ctx(root, to, current, state, emit, ref, None)


def _of_older_fr(ctx: Ctx) -> None:
    """Take over the state of a move that an fr before the clean layout began. It pushed its copy
    in the old layout before its switch. Where the repository reads that copy already, the move
    ends as it began, and `fr placement convert` converts the branch; where nothing reads it, the
    copy is made again, and the old one is refused by name (`move_write.refuse_old_form`)."""
    if ctx.state.get("layout") == forms.CLEAN:
        return
    if ctx.to == paths.QUIET and _current(ctx.root) == paths.QUIET:
        ctx.state["done"] = [s for s in STEPS if s in ctx.state["done"] or s in ("copy", "verify")]
        ctx.state["published"] = True
    elif "switch" not in ctx.state["done"]:
        ctx.state["done"] = []
        ctx.forget()
    ctx.state["layout"] = forms.CLEAN
    ctx.save()


def _in(state: dict[str, Any]) -> str:
    """Where a run's move is finished."""
    where = state.get("workspace")
    return f", in the workspace {forms.plain(where)}" if isinstance(where, str) else ""


def _of_run_again(ctx: Ctx) -> None:
    """Go on with a run's move. While its workspace says stealth nothing is switched here, though
    the state may say so: the workspace was made again. Then every step before the switch is
    made again, on what is in the workspace now; what it wrote before is found and kept."""
    if ctx.run is None or _current(ctx.root) != paths.STEALTH:
        return
    own = _own_run(ctx)  # refused where the run is another workspace's
    ctx.state["run_prefix"] = f"{own.base}/{own.top}"
    ctx.state["workspace"] = resume.workspace(ctx.root)
    ctx.state["done"] = []
    ctx.forget()
    ctx.save()


def _steps(ctx: Ctx) -> str:
    """Run every step not yet done, in order; `done` or `paused`."""
    if (
        ctx.source == paths.REPO
        and ctx.to == paths.QUIET
        and ctx.state["done"] == ["copy", "verify"]
        and "published" not in ctx.state
    ):
        # KEEP_REF preserves an object even before verification. A resumed checkpoint
        # naming that object cannot by itself prove it passed: verify it again.
        ctx.state["done"] = ["copy"]
    for step in STEPS:
        if step in ctx.state["done"]:
            continue
        try:
            STEP_FUNCS[step](ctx)
        except _PausedError as e:
            ctx.save()
            ctx.emit(str(e))
            return "paused"
        except _SourceMovedError:
            raise
        except BaseException:
            if not ctx.state["done"]:
                # Nothing verified yet: a re-run reads the default ref afresh, so a fixed
                # source (a crafted cursor removed) is what it copies.
                ctx.forget()
            ctx.save()
            raise
        ctx.state["done"].append(step)
        ctx.save()
    return "done"


def move(
    root: Path,
    to: str,
    *,
    tracking: str | None = None,
    run: str | None = None,
    emit: Callable[[str], None] = print,
    forge: OpenHeads | None = None,
    queue: QueueBusy | None = None,
    keep_config_from_branch: str | None = None,
) -> str:
    """Move the repo (or, with *run*, one stealth run) to placement *to*. Returns `done`,
    `paused` (the copy into `repo` waits for its PR) or `noop`. A repo-wide move first
    refuses while work is in flight (`blockers`: *forge* and *queue* are its ports), and a
    move from `repo` to quiet while an existing `fr-config` holds files the product does not,
    unless *keep_config_from_branch* names the `fr-config` tip the operator reviewed
    (l-security-r2)."""
    from fr.placement import stealth

    root = Path(root)
    if to not in TARGETS:
        raise MoveError(f"fr placement move: --to is one of {', '.join(TARGETS)}, not {to!r}")
    dirty = dirty_workspaces(root)
    if dirty:
        raise MoveError(
            "fr placement move: refused while a workspace has uncommitted work (R27); commit "
            "or discard it first:\n  " + "\n  ".join(dirty)
        )
    if not state_path(root).is_file() and (pending := pending_boundaries(root)):
        raise MoveError(
            "fr placement move: refused while a run's boundary waits to publish (the move "
            "would strand it at a destination it was never published to); nothing was "
            "written:\n  " + "\n  ".join(pending)
        )
    if run is None:
        busy = blockers(root, forge=forge, queue=queue, emit=emit)
        if busy:
            raise MoveError(
                "fr placement move: refused while work is in flight (R44); nothing was "
                "written:\n  " + "\n  ".join(busy)
            )
    path = state_path(root)
    if path.is_file():
        state = resume.read_state(path)
        if state is None:
            raise MoveError(
                f"fr placement move: cannot read the state of the move in progress ({path}); "
                "nothing was done. fr does not guess which steps ran: restore the file, or, once "
                "you have checked what the move left on origin, remove it and start again"
            )
        if not resume.same_move(state, to, tracking, run):
            raise MoveError(
                f"fr placement move: a move to {state['to']} is in progress ({path}, "
                f"steps done: {', '.join(state['done']) or 'none'}); "
                f"re-run {resume.command(state)} to finish it{_in(state)}"
            )
        if (why := resume.elsewhere(state, root)) is not None:
            raise MoveError(
                f"fr placement move: the move of run {run} is in progress ({path}), and {why}; "
                "nothing was done"
            )
        ref = stealth.parse_ref(state["tracking"]) if state.get("tracking") else None
        ctx = Ctx(root, to, state["from"], state, emit, ref, run)
        _of_older_fr(ctx)
        _of_run_again(ctx)
        ctx.keep_config = keep_config_from_branch
        ctx.gate = _move_gate(ctx)  # the settings, read once when the move starts (R3)
        emit(f"resuming the move to {to} (done: {', '.join(state['done']) or 'nothing'})")
    else:
        fresh = _start(root, to, tracking, run, emit)
        if fresh is None:
            return "noop"
        ctx = fresh
        ctx.keep_config = keep_config_from_branch
        ctx.gate = _move_gate(ctx)
        if ctx.to == paths.QUIET and ctx.source == paths.REPO and ctx.run is None:
            _check_foreign_config(ctx)  # before any state is recorded: nothing to undo
        if ctx.source == paths.QUIET and ctx.run is None:
            # what cannot leave the branch refuses here, before any state is recorded
            ctx.back() if to == paths.REPO else _leaving(ctx)
        ctx.save()
    for attempt in range(MAX_RECOPIES + 1):
        try:
            outcome = _steps(ctx)
        except _SourceMovedError as e:
            # Never switch on a stale copy (review p7-r1): forget it and copy again, on what
            # the destination has now. From the default branch, what cannot be copied again
            # stays there and is named; what `fr` got since would stay unread, so that refuses.
            if ctx.source == paths.REPO and ctx.state["copy"] == _place(ctx).tip:
                ctx.state[EARLIER] = {
                    k: ctx.state[k] for k in ("copy", "parent", "source_sha", "source_print")
                }
            ctx.state["done"] = []
            ctx.forget()
            ctx.save()
            if attempt == MAX_RECOPIES:
                raise MoveError(
                    f"fr placement move: {e}, {MAX_RECOPIES + 1} times in a row; nothing was "
                    f"switched. Re-run `fr placement move --to {to}` once the source is quiet"
                ) from None
            emit(str(e))
            continue
        if outcome != "done":
            return outcome
        break
    path.unlink(missing_ok=True)
    emit(f"moved to placement {to}")
    return "done"
