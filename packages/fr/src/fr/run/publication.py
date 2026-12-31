"""One placement decision for a checked result, a retry, and read-only pickup."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts.commit import StealthPushError, on_default_branch
from fr.artifacts.paths import QUIET, STEALTH, ArtifactSpace, is_snapshot, read_space, space_for
from fr.git import GitRefusal, remote_default_ref, remote_name
from fr.git_policy import ask, boundaries, push
from fr.git_policy.boundaries import Receipt
from fr.git_policy.product import push_product_branch
from fr.git_policy.templates import run_issue
from fr.placement import drift, stealth
from fr.run.ci_evidence import CiEvidenceRefused, CiPending
from fr.run.code_tree import code_tree
from fr.run.model import RunState, RunStateError, dump_run_state, workflow_schema
from fr.run.ticket_inputs import digest
from fr.settings import SettingsError, load_settings

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout

# The CLI supplies the existing live PR guard and conditional CI request. No
# command-layer import in the engine, and no second implementation of either.
GUARDS: ContextVar[tuple[Callable[[Path], None], Callable[[Path, str, bool], None]] | None] = (
    ContextVar("publication_guards", default=None)
)


@dataclass(frozen=True)
class Destination:
    space: ArtifactSpace
    remote: str | None
    branch: str

    @property
    def ref(self) -> str:
        return f"refs/remotes/{self.remote}/{self.branch}"

    def identity(self) -> str:
        if self.remote is None:
            return "local"
        root = self.space.checkout
        push._same_destination(root, self.remote)
        url = push._git(root, "remote", "get-url", "--push", self.remote).strip()
        return digest((self.space.placement, url, self.branch))

    def outstanding(self) -> list[tuple[str, Receipt]]:
        if not self.remote and not boundaries.marker(self.space.checkout).exists():
            return []
        return boundaries.outgoing(self.space.checkout, self.ref)


def destination(
    root: Path, state: RunState, *, reading: bool = False, layout: Layout | None = None
) -> Destination:
    """*layout*: the reader's own, when it has read the placement already."""
    if layout is not None and not layout.archives:
        space = ArtifactSpace(layout.placement, layout.root, layout.own)
    else:
        space = read_space(root) if reading else space_for(root)
    if space.placement == STEALTH:
        found = stealth.marker_tracking(root)
        if not found:
            raise RunStateError("unreadable tracking destination")
        return Destination(space, "origin", found[0].branch)
    remote = remote_name(root)
    if isinstance(remote, GitRefusal):
        raise RunStateError(remote.reason)
    return Destination(space, remote, "fr" if space.placement == QUIET else state.branch)


def _product(root: Path, state: RunState, remote: str, *, compose: bool) -> bool:
    """The same subject and history policy as fr push, never applied to fr itself."""
    settings = load_settings(root).settings
    branch = state.branch
    rng = push.unpushed(root, remote, branch)
    if not rng.commits and rng.remote_sha is None:
        # A fresh quiet feature at an already-published main has no product change.
        base = f"{remote}/{state.base_branch}" if state.base_branch else remote_default_ref(root)
        if (
            isinstance(base, str)
            and not push.run_git(root, ["merge-base", "--is-ancestor", "HEAD", base]).returncode
        ):
            return False
    if not rng.commits and rng.remote_sha == push._sha(root, "HEAD"):
        return False
    issue = run_issue(root)
    push.check_subjects(settings, rng.commits, issue)
    if compose and settings.git.history == "squash-unpushed":
        push.squash(root, settings, branch, rng.commits, issue)
    return True


def before_commit(
    root: Path, state: RunState, paths: list[Path], originals: dict[Path, bytes | None]
) -> str:
    from fr.artifacts.layout import layout_of
    from fr.placement.ledger import known_merged

    dest = destination(root, state)
    try:
        identity = dest.identity()
        if (
            dest.space.placement == QUIET
            and dest.remote
            and _product(root, state, dest.remote, compose=True)
        ):
            fid = dest.space.feature
            if not fid:
                raise RunStateError("missing quiet feature")
            book = layout_of(dest.space).bookkeeping(fid)
            before = book.snapshot()
            for path, data in before.items():
                if push._git(
                    dest.space.root, "--literal-pathspecs", "status", "--porcelain", "--", str(path)
                ):
                    raise RunStateError("cannot record a boundary over dirty feature bookkeeping")
                originals.setdefault(path, data)
            changed = book.add_head(
                push._git(root, "rev-parse", "HEAD").strip(), merged=known_merged(root, fid)
            )
            if changed:
                paths.append(changed)
        return identity
    except (push.PushRefusedError, SettingsError) as error:
        raise RunStateError(f"publication preflight: {error}") from error


def _local_code(root: Path, state: RunState, dest: Destination) -> str | None:
    if dest.space.placement != STEALTH:
        return None
    found = boundaries.history(dest.space.checkout, "HEAD", owner=digest((state.branch, state.run)))
    if found:
        receipt = found[0][1]
        if push.run_git(root, ["merge-base", "--is-ancestor", receipt.product, "HEAD"]).returncode:
            if state.cursor != "deliver" or not push.composed_from(
                root, state.branch, receipt.product
            ):
                return f"local product {receipt.product} unavailable; restore it on this host"
    return None


class PublicationPendingError(RunStateError):
    """The result is committed. Never report that the record was not applied."""


class PublicationWaits(CiPending):  # noqa: N818 — `CiPending`'s form
    """The result is committed, and its proof cannot be rechecked yet (exit 75)."""

    def __init__(self, sha: str, text: str) -> None:
        self.sha = sha
        Exception.__init__(self, text)


def _uncommitted(dest: Destination, state: RunState) -> str | None:
    """A crash after cursor replacement can leave disk ahead of the open intent."""
    from fr.artifacts.layout import layout_of

    path = layout_of(dest.space).path("run", state.run)
    checkout = dest.space.checkout
    result = push.run_git(checkout, ["show", f"HEAD:./{path.relative_to(checkout)}"])
    if result.returncode or result.stdout != path.read_text():
        return "uncommitted cursor bytes; inspect the interrupted write before continuing"
    return None


def waiting(
    root: Path, state: RunState, layout: Layout | None = None, *, foreign: bool = False
) -> str | None:
    """Why something of this host waits to be published, or None. *foreign*: the run is
    delivered and *root* is not its workspace (`tickets.Decision.foreign`), so *root* owes no
    product code of the run."""
    if workflow_schema(state) != 2:
        return None
    try:
        dest = destination(root, state, reading=True, layout=layout)
        if is_snapshot(dest.space):
            # A temporary copy of the pushed branch (a detached checkout reads one): no write
            # of this checkout can be interrupted there, and none waits to publish from it.
            return None
        if reason := _uncommitted(dest, state):
            return reason
        pending = dest.outstanding()
        if pending:
            return f"publication pending for boundary {pending[-1][1].key}"
        return None if foreign else _local_code(root, state, dest)
    except (push.PushRefusedError, SettingsError, RunStateError, OSError, UnicodeError) as exc:
        from fr.run.ticket_inputs import cause  # a unit exports this reason off the host

        return f"unreadable boundary publication ({cause(exc, root)}); repair placement"


def _fetch(dest: Destination) -> str | None:
    remote, branch = dest.remote, dest.branch
    assert remote
    root = dest.space.checkout
    ref = f"refs/heads/{branch}"
    answer = push._git(root, "ls-remote", "--heads", remote, ref).split()
    if not answer:
        if push._sha(root, dest.ref):
            raise push.PushRefusedError(
                "published destination disappeared; inspect before retrying"
            )
        return None
    if answer[0] != push._sha(root, dest.ref):
        push._git(root, "fetch", "--quiet", "--no-tags", remote, f"+{ref}:{dest.ref}")
    return push._git(root, "rev-parse", dest.ref).strip()


def _confirmed(
    root: Path, state: RunState, dest: Destination, receipt: Receipt, tip: str | None, commit: str
) -> bool:
    if not tip:
        return False
    checkout = dest.space.checkout
    matching = boundaries.history(checkout, tip, key=receipt.key)
    if not matching:
        return False
    if len(matching) != 1 or matching[0][1] != receipt:
        raise push.PushRefusedError("conflicting receipt; inspect published content")
    remote_commit = matching[0][0]
    boundaries.verify_replay(checkout, commit, remote_commit)
    if dest.space.placement == QUIET:
        assert dest.remote
        if _product(root, state, dest.remote, compose=False):
            raise push.PushRefusedError("published state does not have matching reachable code")
    elif dest.space.placement != STEALTH and code_tree(root, remote_commit) != receipt.tree:
        raise push.PushRefusedError("published boundary has different code")
    return True


def _publish(root: Path, state: RunState, dest: Destination, commit: str, receipt: Receipt) -> None:
    from fr.artifacts.layout import layout_of
    from fr.run.boundary import clean, head

    remote = dest.remote
    if receipt.owner != digest((state.branch, state.run)):
        raise push.PushRefusedError("another run owns this pending boundary")
    if not remote or dest.identity() != receipt.destination:
        raise push.PushRefusedError("publication destination changed")
    checkout = dest.space.checkout
    rel = layout_of(dest.space).path("run", state.run).relative_to(checkout)
    if push._git(checkout, "show", f"{commit}:./{rel}") != dump_run_state(state):
        raise push.PushRefusedError("cursor differs from committed boundary")
    clean(root, state.branch)
    product = head(root)
    if (dest.space.placement in (QUIET, STEALTH) and product != receipt.product) or code_tree(
        root
    ) != receipt.tree:
        raise push.PushRefusedError("product changed; restore the recorded revision")
    git_dir = Path(push._git(root, "rev-parse", "--absolute-git-dir").strip())
    from fr.artifacts.atomic import write_text_atomic

    marker = boundaries.marker(checkout)
    marker.parent.mkdir(parents=True, exist_ok=True)
    if not marker.exists():
        write_text_atomic(marker, f"{receipt.key} {commit}")
    tip = _fetch(dest)
    if not _confirmed(root, state, dest, receipt, tip, commit):
        if head(checkout) != commit:
            raise push.PushRefusedError("unpublished boundary is not the tip; inspect later writes")
        if dest.space.placement == STEALTH:
            tracking = stealth.marker_tracking(root)
            assert tracking
            token = boundaries.SENDING.set(boundaries.Sending(receipt, product, False))
            try:
                stealth.push_pending(
                    tracking[0], checkout, target_remote=stealth.origin_url(root), target_root=root
                )
            finally:
                boundaries.SENDING.reset(token)
        else:
            drift.refuse(root, "fr push")
            if on_default_branch(root) is not None:
                raise push.PushRefusedError("refusing to publish on the default branch")
            guards = GUARDS.get()
            if not guards:
                raise push.PushRefusedError("resume with fr run advance to apply the push guards")
            guards[0](root)
            quiet = dest.space.placement == QUIET
            code = _product(root, state, remote, compose=not quiet)
            product = head(root)
            if not quiet:
                commit = product
            if load_settings(root).settings.git.push == "ask":
                targets = [dest.branch] + ([state.branch] if quiet and code else [])
                binding = digest(
                    (
                        receipt.key,
                        receipt.payload,
                        receipt.destination,
                        product,
                        targets,
                        head(checkout),
                    )
                )
                ask.require_approval(
                    root,
                    kind="push",
                    git_dir=git_dir,
                    journal=ask.ApprovalJournal("run", state.run),
                    branch=state.branch,
                    head=product,
                    still_current=True,
                    binding=binding,
                    targets=tuple(targets),
                )
            if code:
                guards[1](root, state.branch, True)
            token = boundaries.SENDING.set(boundaries.Sending(receipt, product, code))
            try:
                push_product_branch(root, remote, state.branch, code=code)
            finally:
                boundaries.SENDING.reset(token)
        if not _confirmed(root, state, dest, receipt, _fetch(dest), commit):
            raise push.PushRefusedError(
                f"the push left no published receipt for boundary {receipt.key} on "
                f"{remote} {dest.branch}; inspect that branch"
            )
    ask.consume_run_approval(git_dir, state.branch, state.run)
    marker.unlink(missing_ok=True)


def reconcile(root: Path, state: RunState, receipt: Receipt | None = None) -> bool:
    """True only when this call recovered an earlier publication."""
    if workflow_schema(state) != 2:
        return False
    key = receipt.key if receipt else ""
    try:
        dest = destination(root, state)
        if receipt:
            if receipt.destination == "local":
                return False
            pending = [(push._git(dest.space.checkout, "rev-parse", "HEAD").strip(), receipt)]
        else:
            if reason := _uncommitted(dest, state):
                raise RunStateError(reason)
            pending = dest.outstanding()
        if pending:
            commit, result = pending[-1]
            key = result.key
            if len(pending) > 1:
                ours = digest((state.branch, state.run))
                named = ", ".join(
                    f"{r.key} (owner {'this run' if r.owner == ours else r.owner[:12]})"
                    for _, r in pending
                )
                raise push.PushRefusedError(
                    f"multiple unpublished boundaries: {named}; inspect their owners, which "
                    "publish one at a time"
                )
            if receipt is None and result.owner == digest((state.branch, state.run)):
                from fr.run.proof_recovery import revalidate

                revalidate(root, state, key)
            try:
                _publish(root, state, dest, commit, result)
            except RunStateError as exc:
                raise push.PushRefusedError(str(exc)) from exc
            return receipt is None
        if reason := _local_code(root, state, dest):
            raise RunStateError(reason)
        return False
    except CiPending as exc:  # still pending (75), and the same boundary and remedy
        raise PublicationWaits(exc.sha, _held(key, state, exc)) from exc
    except (
        CiEvidenceRefused,
        push.PushRefusedError,
        ask.AskRefusedError,
        StealthPushError,
        SettingsError,
        OSError,
    ) as exc:
        # The cause carries its own remedy; a plain retry helps only a failed transfer.
        raise PublicationPendingError(_held(key, state, exc)) from exc


def _held(key: str, state: RunState, exc: Exception) -> str:
    return (
        f"boundary {key}: publication pending: {exc}. Once that is dealt with, "
        f"fr run advance {state.run} publishes it"
    )
