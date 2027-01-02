"""Which state directory may write the scope's state branch (derio-net/super-fr#2417).

A copy of a state directory, made with its `.git`, `.state-ref` and `scope-durable.yaml`,
carries the base of the last push, so the compare-and-swap of `fr.triage.state_ref` accepts
it. `.state-writer` tells a copy from the original: it names the directory it was written in,
and `refusal` compares that name with the directory on disk (`os.path.samefile`). A copy, a
moved directory or another scope's file confirms nothing.

The file binds to a place, unlike `.state-ref`, which is valid anywhere. It stays on the host:
it is in no `REF_FILES` entry, no export, and the move of an older clone's state skips it.

The scope's default directory (`~/.cache/fr/triage/<scope>/`) confirms itself the first time
a command asks (`writer_refusal`), unless it holds a `.state-writer` that names another place
or scope, or its `.state-ref` names another scope's branch. Any other directory is confirmed
by the operator, once: `fr triage state writer --yes`.
"""

from __future__ import annotations

import json
import os
import shlex
from pathlib import Path

from fr.artifacts.atomic import write_text_atomic
from fr.triage.errors import TriageError
from fr.triage.model import Scope, legacy_state_dir
from fr.triage.scope_config import scope_id

WRITER_FILE = ".state-writer"
"""`{"path": <real path>, "scope": <scope id>}`: the directory that may write the branch."""


class StateWriterUnconfirmed(TriageError):  # noqa: N818 - the name the spec gives it
    """A state directory that is not the scope's confirmed writer was asked to write the
    state branch, the forge or the queue. *command* confirms it."""

    def __init__(self, reason: str, command: str) -> None:
        super().__init__(
            f"{reason}. fr does not sync or act from it. If it is the scope's live state "
            f"directory, run `{command}` once"
        )
        self.reason, self.command = reason, command


def writer_command(scope: Scope, state_dir: Path) -> str:
    """`fr triage state writer ... --yes` for *state_dir*: the scope's `--repo` or `--org`,
    and `--dir` when it is not the scope's default directory; shell-quoted."""
    args = ["fr", "triage", "state", "writer", "--org" if scope.kind == "org" else "--repo",
            scope.target]  # fmt: skip
    if not _is_default(scope, state_dir):
        args += ["--dir", os.path.abspath(state_dir)]
    return shlex.join([*args, "--yes"])


def unconfirmed(scope: Scope, state_dir: Path, reason: str) -> StateWriterUnconfirmed:
    """The refusal for *reason*, naming the command that confirms *state_dir*."""
    return StateWriterUnconfirmed(reason, writer_command(scope, state_dir))


def notice(scope: Scope, state_dir: Path, reason: str) -> str:
    """The one line a command that only reads or edits local state prints (R4)."""
    return (
        f"note: {reason}, so nothing was fetched or pushed. If it is the scope's live state "
        f"directory, run `{writer_command(scope, state_dir)}` once"
    )


def _load(state_dir: Path) -> tuple[str, str] | str | None:
    """`(path, scope)` from *state_dir*'s `.state-writer`; None when it has none; else why
    it cannot be used."""
    try:
        text = (state_dir / WRITER_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        return f"its {WRITER_FILE} cannot be read ({exc})"
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    recorded = data.get("path") if isinstance(data, dict) else None
    owner = data.get("scope") if isinstance(data, dict) else None
    if not isinstance(recorded, str) or not isinstance(owner, str):
        return f"its {WRITER_FILE} is not valid"
    return recorded, owner


def refusal(state_dir: Path, sid: str) -> str | None:
    """Why *state_dir* is not the confirmed writer of scope *sid*; None when it is. An
    unreadable or malformed file is a reason, never an exception."""
    shown = f"{state_dir} is not a confirmed state directory"
    found = _load(state_dir)
    if found is None:
        base = base_refusal(state_dir, sid)
        return f"{shown}: it holds no {WRITER_FILE}" + (f", and {base}" if base else "")
    if isinstance(found, str):
        return f"{shown}: {found}"
    path, owner = found
    if owner != sid:
        return f"{shown}: its {WRITER_FILE} names another scope ({owner})"
    try:
        same = os.path.samefile(path, state_dir)
    except OSError, ValueError:
        same = False
    if not same:
        return f"{shown}: its {WRITER_FILE} names {path}, so it is a copy or was moved"
    return None


def confirm(state_dir: Path, sid: str) -> None:
    """Write *state_dir*'s `.state-writer` for scope *sid*, atomically. A directory that
    does not exist is refused: this never creates one."""
    if not state_dir.is_dir():
        raise TriageError(f"{state_dir} is not a directory: nothing was confirmed")
    body = json.dumps({"path": str(state_dir.resolve()), "scope": sid}, sort_keys=True)
    write_text_atomic(state_dir / WRITER_FILE, body + "\n")


def writer_refusal(scope: Scope, state_dir: Path, *, sid: str | None = None) -> str | None:
    """Why *state_dir* may not write *scope*'s state branch, or None. *sid* is the id of the
    branch about to be written (default: this host's id for *scope*). The scope's default
    directory confirms itself here when it holds no `.state-writer` and its `.state-ref`
    names no other scope's branch (R2); nothing else is ever confirmed here, and no
    directory is created."""
    sid = sid or scope_id(scope)
    if self_confirms(scope, state_dir, sid=sid):
        try:
            confirm(state_dir, sid)
        except OSError as exc:
            return (
                f"{state_dir} is not a confirmed state directory: its {WRITER_FILE} cannot "
                f"be written ({exc})"
            )
    return refusal(state_dir, sid)


def self_confirms(scope: Scope, state_dir: Path, *, sid: str | None = None) -> bool:
    """Whether *state_dir* is the scope's default directory, holds no `.state-writer`, and
    its `.state-ref` names no other scope's branch (R2): `writer_refusal` confirms it."""
    return (
        not os.path.lexists(state_dir / WRITER_FILE)
        and _is_default(scope, state_dir)
        and base_refusal(state_dir, sid or scope_id(scope)) is None
    )


def _is_default(scope: Scope, state_dir: Path) -> bool:
    """Whether *state_dir* is the scope's default directory on disk, however it is named."""
    try:
        return os.path.samefile(state_dir, legacy_state_dir(scope))
    except OSError:
        return False


def base_refusal(state_dir: Path, sid: str) -> str | None:
    """Why *state_dir*'s `.state-ref` keeps it from being scope *sid*'s writer: it records
    the branch of another scope id (a home copied to another host), or it cannot be read.
    None when it names this scope's branch or the legacy ref, names no ref, or is absent."""
    from fr.triage.state_ref import BASE_FILE, legacy_ref_name, ref_name

    unknown = (
        "so fr cannot tell which branch it belongs to, and confirming it may start a new "
        f"branch, {ref_name(sid)}"
    )
    try:
        text = (state_dir / BASE_FILE).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        return f"its {BASE_FILE} cannot be read ({exc}), {unknown}"
    try:
        data = json.loads(text) if text.startswith("{") else {}
    except json.JSONDecodeError:
        return f"its {BASE_FILE} is not valid, {unknown}"
    ref = data.get("ref") if isinstance(data, dict) else None
    if not isinstance(ref, str) or ref in (ref_name(sid), legacy_ref_name(sid)):
        return None
    return (
        f"its {BASE_FILE} records {ref}, the branch of another scope id: confirming it "
        f"would start a new branch, {ref_name(sid)}"
    )
