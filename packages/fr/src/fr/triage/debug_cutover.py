"""A scope crosses the legacy debug boundary once, even with no readable clones.

The first observation survives a failed write locally, outside REF_FILES. It
is never an admission input. Only the original, unchanged state-ref blob is.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Literal
from uuid import uuid4

import yaml
from pydantic import BaseModel, ConfigDict

from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.view import ArtifactView
from fr.settings import SettingsError
from fr.triage import gitseam, lease, state_ref
from fr.triage.errors import TriageError
from fr.triage.operation_lock import driver_state_lock
from fr.triage.runview import ViewLookup
from fr.triage.scope_config import load_durable
from fr.triage.state_sync import contained
from fr.yamlio import StrictLoader

FILE = "debug-cutover.yaml"
PENDING = ".debug-cutover.pending"


class Cutover(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal[1]
    scope: str
    tips: dict[str, str | None]


def placement(views: ViewLookup | None, workspace: Path | None) -> Callable[[str], str | None]:
    """A driver has its repo map. A standalone collect has at most its own checkout."""

    @cache
    def local() -> tuple[str, gitseam.Checkout]:
        clone = gitseam.Checkout.at(workspace)
        return (clone.origin_repo() or "").lower(), clone

    def tip(repo: str) -> str | None:
        view: ArtifactView | None
        if views is None:
            origin, clone = local()
            if origin != repo.lower():
                return None
            view = clone.view()
        else:
            view = views(repo)
        return view.tip() if view and view.placement != "repo" else None

    return tip


def _original(target: Path, base: str) -> str | None:
    # A missing file (even on a fresh host) must never be recreated at a later tip.
    if gitseam.git(["rev-parse", "--is-shallow-repository"], target).strip() != "false":
        raise TriageError("cannot establish debug cutover in a shallow clone")
    changes = gitseam.git(
        ["log", "--first-parent", "--format=%H", base, "--", f":(top){FILE}"], target
    ).splitlines()
    if len(changes) > 1:
        raise TriageError("the original debug cutover was changed or removed")
    return changes[0] if changes else None


def remember(
    target: Path, sid: str, repos: Iterable[str], tip: Callable[[str], str | None]
) -> str | None:
    """Record the entire first collection or none of it. Never fill gaps later: a repo whose
    tip cannot be read is recorded with none, so it never gets legacy debug credit (a later
    tip would credit runs made after the cutover). Returns what failed, for the caller to
    say: a read that failed is never silent."""
    if (target / FILE).exists() or (target / PENDING).exists():
        return None
    with driver_state_lock(target, say=lambda _: None, what="observe debug cutover"):
        if contained(target, FILE).exists() or contained(target, PENDING).exists():
            return None
        base = state_ref.read_base(target, ref=state_ref.ref_name(sid))
        if base:
            try:
                if _original(target, base):
                    return None
            except TriageError as exc:  # never reseed a disappeared or unreadable scope
                return f"the original debug cutover cannot be read: {exc}"
        tips = {}
        unread = []
        for repo in repos:
            try:
                sha = tip(repo)
            except (OSError, ValueError, TriageError, SettingsError) as exc:
                sha = None
                unread.append(f"{repo} ({exc})")
            tips[repo.lower()] = sha if sha and re.fullmatch("[a-f0-9]{40}", sha) else None
        data = Cutover(schema_version=1, scope=sid, tips=tips)
        write_text_atomic(target / PENDING, yaml.safe_dump(data.model_dump()))
    if unread:
        return (
            f"the placement tip of {', '.join(unread)} could not be read, so it is recorded "
            "with none and never gets legacy debug credit"
        )
    return None


def publish(
    target: Path, sid: str, check: Callable[[], None], push: Callable[[], str | None]
) -> None:
    """Called under the scope writer lock and lease. Roll back on a lost CAS."""
    path = contained(target, FILE)
    pending = contained(target, PENDING)
    if path.exists() or not pending.exists() or not load_durable(target).state_repo:
        return
    check()
    base = state_ref.read_base(target, ref=state_ref.ref_name(sid))
    if base and _original(target, base):
        return
    try:
        text = pending.read_text()
        data = Cutover.model_validate(yaml.load(text, Loader=StrictLoader))  # noqa: S506
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise TriageError(f"unreadable debug cutover: {exc}") from exc
    if data.scope != sid:
        raise TriageError("wrong scope for the debug cutover")
    write_text_atomic(path, text)
    try:
        committed = push()
        if (
            not committed
            or committed != state_ref.read_base(target, ref=state_ref.ref_name(sid))
            or gitseam.show_text(target, committed, FILE) != text
        ):
            raise TriageError("debug cutover was not committed to the state ref")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    pending.unlink()


def settle(
    target: Path,
    sid: str,
    push: Callable[[], str | None],
    release: Callable[[str], tuple[str, str]],
) -> None:
    """A standalone collect has no driver. Acquire the same writer lease by CAS.

    If a driver holds it, leave the original observation for that writer.
    """
    if not (target / PENDING).exists() or not load_durable(target).state_repo:
        return
    with driver_state_lock(target, say=lambda _: None, what="publish debug cutover"):
        identity = f"host:collect-{uuid4().hex}"

        def acquire() -> None:
            lease.acquire(target, identity, datetime.now(UTC), scope_id=sid, push=None)

        try:
            publish(target, sid, acquire, push)
        finally:
            if lease.release(target, identity, scope_id=sid):
                release(identity)


def confirmed(target: Path, sid: str, repo: str) -> str | None:
    """An older client claim, a local draft and a stale reader give no credit (None). A
    read that fails raises `TriageError` with its cause: unknown, never "no credit"."""
    try:
        path = contained(target, FILE)
        if not path.is_file():
            return None
        base = state_ref.read_base(target, ref=state_ref.ref_name(sid))
        if not base or not (original := _original(target, base)):
            return None
        writer = gitseam.show_text(target, original, lease.LEASE_FILE)
        if not writer or not lease.Lease.model_validate(
            yaml.load(writer, Loader=StrictLoader)  # noqa: S506
        ).holder.startswith(f"{sid} "):
            return None
        raw = gitseam.show_bytes(target, base, FILE)
        if not raw or raw != path.read_bytes() or state_ref.ref_lease(target) != (False, None):
            return None
        data = Cutover.model_validate(yaml.load(raw, Loader=StrictLoader))  # noqa: S506
        sha = data.tips.get(repo.lower())
        return sha if data.scope == sid and sha and re.fullmatch("[a-f0-9]{40}", sha) else None
    except (OSError, ValueError, TriageError, yaml.YAMLError) as exc:
        raise TriageError(f"the debug cutover of scope {sid} cannot be read: {exc}") from exc
