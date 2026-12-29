"""Session <-> workspace bindings — traceability (spec 2026-09-04 §5.A).

State (IsolationState.sessions, per repo in the git common dir) is the
source of truth. ~/.cache/fr/sessions/<session_id>.json is an INDEX so a
status line answers "which workspace is this session in" from one small
file. The pipeline sentinel dir is untouched: its PRESENCE arms the Bash
guard, so bindings must not live there (decision d1 refinement).
"""

from __future__ import annotations

import glob
import json
import os
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from .types import (
    IsolationError,
    IsolationState,
    SessionBinding,
    _home,
    list_states,
    load_state,
    save_state,
    stamp_sentinel_workspace,
    state_path,
)


def ambient_binding(
    session: str | None, harness: str, env: Mapping[str, str]
) -> tuple[str | None, str]:
    """The (session, harness) to bind when the caller named none — `fr run
    start` and `fr isolation up --branch <branch>` both default through this, so the two
    entry points cannot drift (2026-09-21 debug journal, C4).

    An explicit `--session` always wins. Otherwise the session is the one fr
    already stamps on every run attempt (`fr.run.telemetry.run_session`,
    one rule, not a second `env.get`), and the harness is detected. Before
    this, binding was left to a PostToolUse hook whose start-anchored `^fr …`
    regex never matched `uv run fr …` — the form this repo's own AGENTS.md
    mandates — so fr-goal workspaces reported `sessions=none` and the Stop
    idle guard, which finds a run only through the binding, stayed inert.
    Never invents a session: none in the environment means none bound.
    """
    from fr.harness.detect import detect_harness
    from fr.run.telemetry import run_session

    if session:
        return session, harness
    ambient = run_session(env)
    if ambient is None:
        return None, harness
    if harness == "unknown":
        harness = detect_harness(env) or "unknown"
    return ambient, harness


def sessions_dir() -> Path:
    return Path(os.environ.get("FR_SESSIONS_DIR", str(_home() / ".cache" / "fr" / "sessions")))


def session_index_path(session_id: str) -> Path:
    if not session_id or "/" in session_id or session_id in (".", ".."):
        raise IsolationError(f"invalid session id {session_id!r}")
    return sessions_dir() / f"{session_id}.json"


def idle_guard_path(session_id: str) -> Path:
    """Where `fr-run-idle-guard.sh` remembers the run position it last acted
    on for this session — its loop breaker (2026-09-20 unit-record-unification
    spec §4.G). Beside the index and dying with it, and deliberately NOT
    `*.json`: `stale_session_indexes` globs those as indexes. The hook spells
    this path itself (it is bash); `test_run_idle_guard.py` pins the two to
    each other."""
    return session_index_path(session_id).with_suffix(".idle-guard")


def _drop_index(session_id: str) -> None:
    session_index_path(session_id).unlink(missing_ok=True)
    idle_guard_path(session_id).unlink(missing_ok=True)


def read_session_index(session_id: str) -> dict[str, Any] | None:
    p = session_index_path(session_id)
    if not p.is_file():
        return None
    try:
        return cast("dict[str, Any]", json.loads(p.read_text()))
    except json.JSONDecodeError:
        return None


def _write_index(state: IsolationState, b: SessionBinding) -> Path:
    p = session_index_path(b.session_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(
            {
                "session_id": b.session_id,
                "harness": b.harness,
                "repo_root": str(state.repo_root),
                "branch": state.branch,
                "worktree": str(state.worktree),
                "profile": state.profile,
                "attached_at": b.attached_at,
            },
            indent=2,
        )
        + "\n"
    )
    return p


def _without(state: IsolationState, session_id: str) -> IsolationState:
    return state.model_copy(
        update={"sessions": [b for b in state.sessions if b.session_id != session_id]}
    )


def _drop_binding(repo_root: Path, branch: str, session_id: str) -> bool:
    state = load_state(repo_root, branch)
    if state is None or all(b.session_id != session_id for b in state.sessions):
        return False
    save_state(_without(state, session_id))
    return True


def attach(
    repo_root: Path, branch: str, session_id: str, harness: str = "unknown"
) -> IsolationState:
    """Bind `session_id` to the workspace (idempotent). A session holds at most ONE
    binding: any previous one — in this repo or, via the index, another — is dropped."""
    state = load_state(repo_root, branch)
    if state is None:
        raise IsolationError(
            f"no isolation workspace for branch {branch!r} — "
            "run `fr isolation up --branch <branch>` first."
        )
    prev = read_session_index(session_id)
    if prev and (Path(prev.get("repo_root", "")) != repo_root or prev.get("branch") != branch):
        _drop_binding(Path(prev["repo_root"]), prev["branch"], session_id)
    for other in list_states(repo_root):
        if other.branch != branch:
            _drop_binding(repo_root, other.branch, session_id)
    now = datetime.now(UTC).isoformat()
    held = next((b for b in state.sessions if b.session_id == session_id), None)
    b = SessionBinding(
        session_id=session_id,
        harness=harness,
        attached_at=now,
        first_attached_at=(held.first_attached_at or held.attached_at) if held else now,
    )
    base = _without(state, session_id)
    new = base.model_copy(update={"sessions": [*base.sessions, b]})
    save_state(new)
    _write_index(new, b)
    stamp_sentinel_workspace(session_id, new.worktree)
    return new


def detach(session_id: str, repo_root: Path | None = None, branch: str | None = None) -> list[str]:
    """Unbind the session wherever it is bound (index + optional explicit target).
    Returns the branches it was detached from; [] when it held no binding."""
    targets: list[tuple[Path, str]] = []
    idx = read_session_index(session_id)
    if idx and idx.get("repo_root") and idx.get("branch"):
        targets.append((Path(idx["repo_root"]), idx["branch"]))
    if repo_root is not None:
        branches = [branch] if branch else [s.branch for s in list_states(repo_root)]
        targets.extend((repo_root, b) for b in branches)
    detached: list[str] = []
    for r, b in dict.fromkeys(targets):
        if _drop_binding(r, b, session_id):
            detached.append(b)
    _drop_index(session_id)
    return detached


def detach_all(state: IsolationState) -> list[str]:
    """`down`: unbind every session of this workspace and drop their index files.

    Safe to call AFTER the workspace was torn down: the state file is only
    rewritten when it still exists, so a retired workspace is never resurrected
    with an empty `sessions` list (the CLI detaches on successful `down` only —
    a refused `down` keeps its bindings, spec §5.A "the workspace it removes")."""
    ids = [b.session_id for b in state.sessions]
    for sid in ids:
        idx = read_session_index(sid)
        if (
            idx
            and idx.get("branch") == state.branch
            and Path(idx.get("repo_root", "")) == state.repo_root
        ):
            _drop_index(sid)
    if ids and state_path(state.repo_root, state.branch).is_file():
        save_state(state.model_copy(update={"sessions": []}))
    return ids


SESSION_IDLE_LIMIT = timedelta(hours=48)
"""How long a bound session may be silent before gc takes it for dead: the age at which the
pipeline sentinel of an inactive session is dropped (`fr-pipeline-sentinel.sh`)."""


def _last_seen(b: SessionBinding) -> datetime | None:
    """When the session last did something this host can tell, or None for "cannot tell".

    Its attach; the newest write to any Claude Code transcript of that id, subagents
    included (the file's time, so a transcript fr cannot parse still counts, and whatever
    harness the binding names: `up --session` may record `unknown`); and, unless the binding
    is Claude Code's, its newest message in the other harnesses' stores. A store that is there
    and cannot be read is "cannot tell"; a session no store knows has only its attach."""
    from fr.run.telemetry import parse_timestamp, transcript_root
    from fr.usage.readers import READERS
    from fr.usage.sources import read_session, source_of

    seen = [parse_timestamp(b.attached_at)]
    root, name = transcript_root(os.environ), glob.escape(b.session_id)
    for path in (*root.glob(f"*/{name}.jsonl"), *root.glob(f"*/{name}/**/*.jsonl")):
        seen.append(datetime.fromtimestamp(path.stat().st_mtime, UTC))
    others = [h for h in READERS if h != "claude-code"]
    if b.harness in ("claude", *READERS):
        others = [h for h in others if h == b.harness]
    for harness in others:
        record = read_session(harness, b.session_id, os.environ)
        store = source_of(harness, b.session_id, os.environ)
        if "unreadable" in (record.unavailable or "") and store is not None and store.exists():
            return None
        seen += [parse_timestamp(m.ts) for m in record.messages]
    return max((t for t in seen if t is not None), default=None)


def live_session(state: IsolationState, now: datetime | None = None) -> str | None:
    """Why gc must keep a workspace a session may still work in (gh#2018), or None.

    A session that ends normally is unbound (`SessionEnd`, `session.deleted`), so a binding
    left behind is an open session or a crashed one. The crashed one goes silent: it holds the
    workspace for `SESSION_IDLE_LIMIT` after it was last seen, then no longer.

    Limit: a session that was exited and then resumed, or cleared, has no binding until its
    next `fr isolation up|exec|attach` or `fr run start`."""
    now = now or datetime.now(UTC)
    for b in state.sessions:
        seen = _last_seen(b)
        if seen is None or now - seen < SESSION_IDLE_LIMIT:
            when = "unknown" if seen is None else seen.isoformat(timespec="seconds")
            return f"session {b.session_id} ({b.harness}) is bound to it, last seen {when}"
    return None


def stale_session_indexes() -> list[tuple[Path, dict[str, Any]]]:
    """Index files whose worktree is gone, whose state no longer lists the
    session, or which do not parse. Pure — gc decides what to do."""
    d = sessions_dir()
    if not d.is_dir():
        return []
    stale: list[tuple[Path, dict[str, Any]]] = []
    for p in sorted(d.glob("*.json")):
        try:
            data = json.loads(p.read_text())
        except json.JSONDecodeError:
            stale.append((p, {}))
            continue
        wt = Path(data.get("worktree", ""))
        state = (
            load_state(Path(data["repo_root"]), data["branch"])
            if data.get("repo_root") and data.get("branch")
            else None
        )
        listed = state is not None and any(
            b.session_id == data.get("session_id") for b in state.sessions
        )
        if not wt.is_dir() or not listed:
            stale.append((p, data))
    return stale
