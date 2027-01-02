"""A scope's durable copy: the branch `refs/heads/fr-triage/<scope-id>` (spec
2026-10-07-cloud-triage R5, §B).

The ref points at a commit whose tree is the explicit list `REF_FILES`, not the export
set: the authored state `fr.triage.state_sync` exports (asserted a subset by the tests),
plus the merge stops, the lease, the scope's durable settings and the cloud runner's
mailbox. `facts.json`, the rendered pages, the host-only `scope.yaml`, the host id and
the looping driver's own `driver.yaml` and `driver-failures.yaml` (`fr.triage.driver_record`)
never ride on it: fr rebuilds the first two, and the rest are this host's.

A push is a compare-and-swap (`--force-with-lease=<ref>:<old>`): a second writer, or a
lost lease, fails the push (`StateRefConflict`) rather than overwriting. A push the
remote refuses for any other reason (a permission, a hook, a proxy's HTTP 403) is
`StateRefPushRefused`: nothing moved, and the caller decides whether that is fatal. The
commit is built in a temporary index, so the workspace's index, HEAD and files never
move; it is an orphan whose tree is only `REF_FILES`, so the branch shares no history
with the repo's code and is never a PR's base.

Why a branch: a Claude Code cloud session's git proxy writes only `refs/heads/*` (it
creates and force-updates branches, and refuses every ref outside `refs/heads/`, branch
deletion and REST ref writes; measured 2026-10-08, debug journal
2026-10-08-cloud-state-ref-proxy). The state used to live at `refs/fr/triage/<scope-id>`
(`legacy_ref_name`): a fetch that finds no branch restores from that ref, records it as
the base's ref, and so the first push creates the branch. The legacy ref is never
deleted (the proxy would refuse that too).

Only the scope's confirmed state directory writes the ref (`fr.triage.state_writer`,
gh#2417): `push_state` refuses any other one and `release_lease_ref` releases nothing from
it, so a copy of the directory, whose base would pass the compare-and-swap, moves nothing.
`fetch_state` does not check: it changes only the directory it was given.

Every git process starts in `fr.triage.gitseam`. The clone that holds the objects is
the git toplevel of the state directory (it lives in the workspace, R4), or *repo*.

`read_base` / the `.state-ref` file: the sha this state directory was last fetched
from or pushed to, with the remote and ref it came from (p3-r4), the `expected_old` of
its next push to that same remote and ref. A base recorded for another remote or ref is
no base at all; one the remote no longer has is discarded, never reported as another
writer's push. A fetch never overwrites changes not yet pushed (the local entries
differ from the base's tree), and it removes the entries the ref no longer carries.
Files keep their git mode across the ref (p3-r12).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from fr._hosts import redact_url
from fr.triage import gitseam, state_sync
from fr.triage.errors import TriageError
from fr.triage.model import Scope

REF_FILES: tuple[str, ...] = (
    "judgements.yaml",
    "origins.yaml",
    "subsystems.yaml",
    "board/",  # the old fragment directory of Overview and Issues, still a fallback input
    "backlog/",  # Overview's old fragment directory, still a fallback input
    "overview/",
    "issues/",
    "origins/",
    "architecture/",
    "history/",
    "snapshots/",
    "definitions/",
    "authored-src/",
    "merge-stops.json",
    "lease.yaml",
    "scope-durable.yaml",
    "debug-cutover.yaml",
    "requests.yaml",
    "sessions.yaml",
    "rehomes.yaml",
    "drive-pages.json",
    "dwell.json",
)
"""THE list of what the state ref carries: a name ending in `/` is a directory, taken
whole (every regular file under it, never through a symlink)."""

OBSERVED_FILES: tuple[str, ...] = ("dwell.json", "definitions/")
"""`REF_FILES` entries that are observation, not authored state (spec
2026-11-27-board-session-state R5; the definition record, 2026-12-batch-origins-freshness
R17): `fetch_state` never counts one, or a file under a directory entry, as a clash, so a
moved ref's copy overwrites the local one and a local file the ref lacks goes. Every other
entry keeps the clash check."""

REF_PREFIX = "refs/heads/fr-triage/"
LEGACY_REF_PREFIX = "refs/fr/triage/"
"""Where the state ref lived before it became a branch: read for migration, never
written or deleted."""
BASE_FILE = ".state-ref"
RETRY_LINE = (
    "Fetch the state again (`fr triage state fetch --discard-local` drops the change that "
    "was not pushed) and retry the command"
)
"""THE fetch-and-retry line every push conflict ends with (cloud-triage §B, p3-r1)."""


class StateRefConflict(TriageError):  # noqa: N818 - the name the plan and spec use
    """The remote's ref is not the one this push was based on: someone else wrote it."""


class StateRefPushFailed(TriageError):  # noqa: N818 - named beside StateRefConflict
    """The push did not complete and no lease was stale: a connection that failed, or the
    remote's refusal (`StateRefPushRefused`). The state stays local until a push succeeds."""


class StateRefPushRefused(StateRefPushFailed):
    """The remote refused the push (a permission, a hook, a proxy), and no lease was stale:
    nothing on the remote moved, and the state stays local until a push succeeds."""


class StateRefLandedError(TriageError):
    """The ref landed but this host could not record the new base."""


def _check_scope_id(scope_id: str) -> None:
    if not scope_id or "/" in scope_id or scope_id.startswith("."):
        raise TriageError(f"{scope_id!r} is not a scope id")


def ref_name(scope_id: str) -> str:
    """`refs/heads/fr-triage/<scope-id>`: the branch the state is fetched from and
    pushed to."""
    _check_scope_id(scope_id)
    return f"{REF_PREFIX}{scope_id}"


def legacy_ref_name(scope_id: str) -> str:
    """`refs/fr/triage/<scope-id>`: where an older fr kept the state; only read."""
    _check_scope_id(scope_id)
    return f"{LEGACY_REF_PREFIX}{scope_id}"


def _listed(rel: str, entries: Iterable[str]) -> bool:
    """Whether *rel* is one of *entries*, or lies under one that ends in `/`."""
    parts = PurePosixPath(rel).parts
    return any(
        (len(parts) > 1 and parts[0] == entry[:-1]) if entry.endswith("/") else rel == entry
        for entry in entries
    )


def _allowed(rel: str) -> bool:
    """Whether *rel* (POSIX, relative) is a `REF_FILES` entry or lies under one."""
    parts = PurePosixPath(rel).parts
    if not parts or any(p in ("", ".", "..") for p in parts) or rel.startswith("/"):
        return False
    return _listed(rel, REF_FILES)


def ref_entries(state_dir: Path) -> list[str]:
    """The `REF_FILES` entries that exist in *state_dir* as regular files, sorted; a
    symlink is never followed and never carried, at any depth."""
    out: list[str] = []
    for entry in REF_FILES:
        name = entry.rstrip("/")
        path = state_dir / name
        if path.is_symlink():
            continue
        if entry.endswith("/"):
            if path.is_dir():
                out += [rel for rel, link in state_sync._walk(state_dir, PurePosixPath(name))
                        if not link]  # fmt: skip
        elif path.is_file():
            out.append(name)
    return sorted(out)


def _repo(state_dir: Path, repo: Path | None) -> Path:
    if repo is not None:
        return repo
    probe = state_dir
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    root = gitseam.toplevel(probe)
    if root is None:
        raise TriageError(
            f"{state_dir} is in no git clone: the state ref is written from the workspace "
            "that holds the state (--workspace)"
        )
    return root


def read_base(state_dir: Path, *, remote: str | None = None, ref: str | None = None) -> str | None:
    """The sha *state_dir* was last fetched from or pushed to; None when never. Given
    *remote* and *ref*, only a base recorded for that same remote and ref counts (p3-r4):
    a base for another one, or one recorded before the remote was (a bare sha), is None."""
    try:
        text = (state_dir / BASE_FILE).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    try:
        data = json.loads(text) if text.startswith("{") else {"sha": text}
    except json.JSONDecodeError:
        return None
    sha = data.get("sha") if isinstance(data, dict) else None
    if not isinstance(sha, str) or not sha:
        return None
    if remote is not None and data.get("remote") != remote:
        return None
    if ref is not None and data.get("ref") != ref:
        return None
    return sha


def ref_lease(state_dir: Path) -> tuple[bool, bytes | None] | None:
    """What the scope's state ref holds of the drive lease now (gates-and-queue R34a): None
    when the scope has no state repo (its lease is `state_dir`'s alone); else whether the ref
    moved since *state_dir*'s base (this runner's last fetch or push), and, when it moved, the
    bytes of its `lease.yaml` (None: it holds none). The ref is fetched into git's own
    fetched-refs area: *state_dir* is never touched. A ref that cannot be read, is gone, or a
    base that names no remote of a scope that has a state repo raises `TriageError`, never
    reads as "unchanged"."""
    from fr.triage.scope_config import load_durable

    if load_durable(state_dir).state_repo is None:
        return None
    try:
        text = (state_dir / BASE_FILE).read_text(encoding="utf-8").strip()
        data = json.loads(text) if text.startswith("{") else {}
    except (OSError, json.JSONDecodeError) as exc:
        raise TriageError(f"the state ref's base in {state_dir} could not be read: {exc}") from exc
    sha, remote, ref = (data.get(k) if isinstance(data, dict) else None
                        for k in ("sha", "remote", "ref"))  # fmt: skip
    if not (isinstance(sha, str) and isinstance(remote, str) and isinstance(ref, str)):
        raise TriageError(
            f"{state_dir} records no state ref it was fetched from or pushed to, so the drive "
            "lease on it could not be read"
        )
    shown = redact_url(remote)
    try:
        cwd = _repo(state_dir, None)
        now = gitseam.fetch_ref(cwd, remote, ref)
    except gitseam.GitError as exc:
        raise TriageError(f"the state ref {ref} on {shown} could not be read: {exc}") from exc
    if now is None:
        raise TriageError(f"the state ref {ref} on {shown} could not be read: it is gone")
    if now == sha:
        return False, None
    blobs = {rel: blob for _m, blob, rel in gitseam.tree_files(cwd, now)}
    blob = blobs.get("lease.yaml")
    return True, (gitseam.blob_bytes(cwd, blob) if blob is not None else None)


def _write_base(state_dir: Path, sha: str, *, remote: str, ref: str) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"sha": sha, "remote": remote, "ref": ref}, sort_keys=True)
    (state_dir / BASE_FILE).write_text(f"{body}\n", encoding="utf-8")


def _clear_base(state_dir: Path) -> None:
    (state_dir / BASE_FILE).unlink(missing_ok=True)


def _umask() -> int:
    """This process's umask (read by setting and restoring it: Python has no getter)."""
    current = os.umask(0o022)
    os.umask(current)
    return current


def _write_bytes(state_dir: Path, rel: str, content: bytes, *, executable: bool = False) -> None:
    """Write *content* to `state_dir/rel` atomically, refusing any path through a symlink
    or outside *state_dir* (`state_sync.contained`). The file takes the mode a new file
    gets under the user's umask, executable when the ref says `100755` (p3-r12)."""
    state_dir.mkdir(parents=True, exist_ok=True)
    target = state_sync.contained(state_dir, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    state_sync.contained(state_dir, rel)  # again, now that the parents exist
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".fr-ref-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(content)
        os.chmod(tmp, (0o777 if executable else 0o666) & ~_umask())
        os.replace(tmp, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


Tree = dict[str, tuple[str, str]]
"""`REF_FILES` path -> (git mode, blob sha): what a state directory or a ref holds."""


def local_tree(state_dir: Path, *, repo: Path | None = None) -> Tree:
    """What *state_dir*'s `REF_FILES` entries are now, as the ref would carry them."""
    if not state_dir.is_dir():
        return {}
    cwd = _repo(state_dir, repo)
    entries = ref_entries(state_dir)
    blobs = gitseam.hash_paths(cwd, state_dir, entries)
    return {
        rel: (gitseam.file_mode(state_dir / rel), blob)
        for rel, blob in zip(entries, blobs, strict=True)
    }


def ref_tree(cwd: Path, sha: str | None) -> Tree:
    """The `REF_FILES` entries commit *sha* carries; `{}` for None or a commit this
    clone does not have."""
    if sha is None or not gitseam.has_commit(cwd, sha):
        return {}
    return {rel: (mode, blob) for mode, blob, rel in gitseam.tree_files(cwd, sha) if _allowed(rel)}


def fetch_state(
    state_dir: Path,
    remote_repo: str,
    scope_id: str,
    *,
    repo: Path | None = None,
    discard_local: bool = False,
    warn: Callable[[str], None] | None = None,
) -> str | None:
    """Fetch the scope's ref from *remote_repo* (a URL or path git can push to) and make
    *state_dir*'s `REF_FILES` entries exactly the ref's, byte for byte and mode for mode:
    its sha, or None (nothing written) when the remote has no such ref. A path in the ref
    outside `REF_FILES` is ignored; an entry the ref no longer carries is removed.

    When the remote has no branch (`ref_name`) but has the legacy ref
    (`legacy_ref_name`), the state comes from the legacy ref, and the base records the
    legacy ref: it is never the expected-old of a push to the branch, so the first push
    creates the branch.

    Changes not yet pushed are never overwritten (p3-r4): when the ref moved past this
    directory's base and the directory differs from that base, `StateRefConflict`, and
    nothing is written, unless *discard_local*. When the ref has not moved, local changes
    are kept and nothing is written. An `OBSERVED_FILES` entry is never a clash: the moved
    ref's copy (or its absence) wins over the local one. *warn* is told of each entry of the
    definition record that goes this way before it was pushed."""
    cwd = _repo(state_dir, repo)
    ref = ref_name(scope_id)
    sha = gitseam.fetch_ref(cwd, remote_repo, ref)
    if sha is None:
        legacy = legacy_ref_name(scope_id)
        sha = gitseam.fetch_ref(cwd, remote_repo, legacy)
        if sha is not None:
            ref = legacy  # migration: read the old ref; the next push creates the branch
    if sha is None:
        if any(
            read_base(state_dir, remote=remote_repo, ref=r) is not None
            for r in (ref, legacy_ref_name(scope_id))
        ):
            _clear_base(state_dir)  # the remote no longer has it: no base, not a writer
        return None
    base = read_base(state_dir, remote=remote_repo, ref=ref)
    if sha == base and not discard_local:
        return sha
    theirs = ref_tree(cwd, sha)
    mine = local_tree(state_dir, repo=cwd)
    if mine != theirs:
        was = ref_tree(cwd, base)
        clashes = sorted(
            rel
            for rel in mine.keys() | theirs.keys()
            if mine.get(rel) != theirs.get(rel)
            and mine.get(rel) != was.get(rel)
            and not _listed(rel, OBSERVED_FILES)
        )
        if clashes and not discard_local:
            raise StateRefConflict(
                f"{state_dir} has changes not pushed to {ref} on {redact_url(remote_repo)} "
                f"({', '.join(clashes)}), and the ref has moved since: fetching would "
                "overwrite them. Copy them aside, then `fr triage state fetch "
                "--discard-local` and apply them again"
            )
        lost = sorted(
            rel
            for rel, held in mine.items()
            if rel.startswith("definitions/") and held not in (theirs.get(rel), was.get(rel))
        )
        if lost and warn is not None:
            warn(
                f"the state branch's definition record replaced what this host had not pushed: "
                f"{', '.join(lost)}; a definition change recorded only there is lost"
            )
        for rel, (mode, blob) in sorted(theirs.items()):
            if mine.get(rel) != (mode, blob):
                content = gitseam.blob_bytes(cwd, blob)
                _write_bytes(state_dir, rel, content, executable=mode == "100755")
        for rel in sorted(mine.keys() - theirs.keys()):
            state_sync.contained(state_dir, rel).unlink(missing_ok=True)
    _write_base(state_dir, sha, remote=remote_repo, ref=ref)
    apply_durable(state_dir)
    return sha


def apply_durable(state_dir: Path) -> None:
    """Carry the restored `scope-durable.yaml` to where this host reads it (cloud-triage
    §B, R11): `state_repo` mirrored into `scope.yaml`, and `forge_api` written to
    `~/.config/fr/forge.yaml` only when that file is absent (the host file always wins)."""
    from fr import forgeapi
    from fr.triage.scope_config import load_durable, load_scope_config, mirror_state_repo

    durable = load_durable(state_dir)
    if durable.state_repo and load_scope_config(state_dir).state_repo != durable.state_repo:
        mirror_state_repo(state_dir, durable.state_repo)
    if durable.forge_api is not None:
        forgeapi.write_default(durable.forge_api)


def push_state(
    state_dir: Path,
    remote_repo: str,
    scope_id: str,
    *,
    expected_old: str | None,
    scope: Scope,
    state_repo: str,
    client: Any,
    repo: Path | None = None,
    judgements_only: bytes | None = None,
) -> str:
    """Commit *state_dir*'s `REF_FILES` entries and push them to the scope's ref on
    *remote_repo* (the git URL or path of *state_repo*), only if the remote's ref is still
    *expected_old* (None: it must not exist yet). The new sha; `StateRefConflict` when the
    remote moved, `StateRefPushRefused` when the remote refused the push for any other
    reason (a permission, a hook, a proxy's HTTP 403), and either way nothing on the
    remote changed; `StateRefPushFailed` itself when the connection failed (gh#1959). The
    base is kept each time.

    First, the privacy guard (R8): *state_repo*'s visibility is read from the forge through
    *client* (`GET repos/{state_repo}`), and the push is refused (`PrivacyError`, nothing
    written) when it cannot be read, or when it is public and the state names a private
    repo's issue.

    Before anything, *state_dir* must be the scope's confirmed state directory
    (`fr.triage.state_writer`, gh#2417 R5): a copy raises `StateWriterUnconfirmed`, whoever
    calls."""
    from fr.triage.privacy import guard_state
    from fr.triage.state_writer import unconfirmed, writer_refusal

    if (reason := writer_refusal(scope, state_dir, sid=scope_id)) is not None:
        raise unconfirmed(scope, state_dir, reason)
    cwd = _repo(state_dir, repo)
    ref, shown = ref_name(scope_id), redact_url(remote_repo)
    parent = expected_old if expected_old and gitseam.has_commit(cwd, expected_old) else None
    sha = gitseam.commit_tree_from_paths(
        cwd, state_dir, ref_entries(state_dir), parent=parent, message=f"fr triage state {ref}"
    )
    # The guard scans the commit just built, not the directory again: a write to a carried
    # file after the scan cannot reach the ref unscanned. The commit is only local until
    # the push below, so a refusal leaves the remote untouched.
    candidate = {rel: (mode, blob) for mode, blob, rel in gitseam.tree_files(cwd, sha)}
    if judgements_only is not None:
        # A scoped repair must never adopt unrelated edits, even ones racing the commit.
        before = (
            {rel: (mode, blob) for mode, blob, rel in gitseam.tree_files(cwd, parent)}
            if parent
            else {}
        )
        key = "judgements.yaml"
        if (
            key not in before
            or key not in candidate
            or candidate != before | {key: (before[key][0], candidate[key][1])}
            or gitseam.blob_bytes(cwd, candidate[key][1]) != judgements_only
        ):
            raise StateRefConflict("state changed while preparing the close-out; preview again")
    guard_state(
        state_dir,
        scope=scope,
        state_repo=state_repo,
        client_for=lambda _r: client,
        carried=sorted(candidate),
        read=lambda rel: gitseam.blob_bytes(cwd, candidate[rel][1]),
    )
    if judgements_only is not None and local_tree(state_dir, repo=cwd) != candidate:
        raise StateRefConflict("local state changed during the privacy check; preview again")
    try:
        landed = gitseam.push_ref_cas(cwd, remote_repo, sha, ref, expected_old=expected_old)
        if (
            not landed
            and judgements_only is None
            and expected_old is not None
            and "debug-cutover.yaml" not in candidate
            and not gitseam.remote_ref(cwd, remote_repo, ref)
        ):
            # The remote no longer has the ref at all (p3-r4): the base is stale, not a sign
            # of another writer. Create it, still as a compare-and-swap.
            landed = gitseam.push_ref_cas(cwd, remote_repo, sha, ref, expected_old=None)
    except gitseam.PushRefusedError as exc:
        raise StateRefPushRefused(
            f"{shown} refused the push of {ref} (not another writer: the ref did not move): {exc}"
        ) from exc
    except gitseam.TransientPushError as exc:
        raise StateRefPushFailed(
            f"the push of {ref} to {shown} did not complete (a failed connection, not a "
            f"refusal): {exc}"
        ) from exc
    if not landed:
        raise StateRefConflict(
            f"{ref} on {shown} is no longer {expected_old or 'absent'}: another writer "
            f"pushed it. {RETRY_LINE}"
        )
    try:
        _write_base(state_dir, sha, remote=remote_repo, ref=ref)
    except OSError as exc:
        if judgements_only is None:
            raise
        raise StateRefLandedError(
            f"{ref} landed at {sha}, but its local base could not be saved: {exc}; "
            "run fr triage state fetch for this scope"
        ) from exc
    return sha


def unpushed_changes(state_dir: Path, *, repo: Path | None = None) -> bool:
    """Whether *state_dir*'s `REF_FILES` entries, bar `lease.yaml`, differ from the tree of
    the base it last fetched or pushed (none: an empty tree): state its last push did not
    carry (spec 2026-11-30-batch-driver-resilience R9). A state directory in no clone has no
    ref to differ from, so False."""
    from fr.triage.lease import LEASE_FILE

    try:
        cwd = _repo(state_dir, repo)
    except TriageError:
        return False
    recorded = read_base(state_dir)
    if recorded is not None and not gitseam.has_commit(cwd, recorded):
        return False  # the base left the clone: what was pushed cannot be told (p2-r5)
    base = ref_tree(cwd, recorded)
    now = local_tree(state_dir, repo=cwd)
    return {k: v for k, v in now.items() if k != LEASE_FILE} != {
        k: v for k, v in base.items() if k != LEASE_FILE
    }


def release_lease_ref(
    state_dir: Path,
    remote_repo: str,
    scope_id: str,
    holder: str,
    *,
    expected_old: str | None,
    repo: Path | None = None,
) -> tuple[Literal["pushed", "nothing", "absent", "foreign", "lost", "unconfirmed"], str]:
    """Remove *holder*'s lease from the scope's ref, and nothing else (spec
    2026-11-30-batch-driver-resilience R8, gh#1835): a commit on *expected_old* (the base
    *state_dir* last fetched or pushed) whose tree is that base's tree minus `lease.yaml`,
    pushed once as a compare-and-swap onto that base, never by recreating a missing ref.
    It reads one blob (the base's `lease.yaml`) and carries no byte the ref did not already
    hold, so it skips the privacy scan. "nothing": no usable base, or the base's lease is
    absent, unreadable or another holder's. "lost": the ref moved or is gone, or the remote
    refused; nothing on it changed. "unconfirmed": the connection failed (gh#1959). The
    second element says why, "" when pushed (p2-r2). A *state_dir* that is not the scope's
    confirmed state directory (`fr.triage.state_writer`, gh#2417 R5) is "nothing" too,
    with the reason: this never raises for it."""
    import yaml
    from pydantic import ValidationError

    from fr.triage.lease import LEASE_FILE, Lease, holder_of
    from fr.triage.state_writer import refusal

    if (reason := refusal(state_dir, scope_id)) is not None:
        return "nothing", reason
    cwd = _repo(state_dir, repo)
    ref, shown = ref_name(scope_id), redact_url(remote_repo)
    if expected_old is None:
        return "nothing", "this state was never fetched or pushed, so the ref holds no lease of it"
    if not gitseam.has_commit(cwd, expected_old):
        return "nothing", f"the base {expected_old[:12]} is not in the state clone"
    blobs = {rel: blob for _m, blob, rel in gitseam.tree_files(cwd, expected_old)}
    if LEASE_FILE not in blobs:
        return "absent", "the ref holds no lease"
    try:
        lease = Lease.model_validate(
            yaml.safe_load(gitseam.blob_bytes(cwd, blobs[LEASE_FILE]).decode("utf-8"))
        )
    except ValueError, yaml.YAMLError, ValidationError:
        return "nothing", "the ref's lease cannot be read"
    if lease.holder != holder_of(scope_id, holder):
        return "foreign", f"the ref's lease is another holder's ({lease.holder})"
    sha = gitseam.commit_tree_without(
        cwd, parent=expected_old, path=LEASE_FILE, message=f"fr triage state {ref}: release lease"
    )
    try:
        landed = gitseam.push_ref_cas(cwd, remote_repo, sha, ref, expected_old=expected_old)
    except gitseam.PushRefusedError as exc:
        return "lost", f"{shown} refused the push: {exc}"
    except gitseam.TransientPushError as exc:
        return "unconfirmed", f"the push to {shown} did not complete: {exc}"
    if not landed:
        return (
            "lost",
            f"{ref} moved or is gone on {shown}: another writer pushed it",
        )
    try:
        _write_base(state_dir, sha, remote=remote_repo, ref=ref)
    except OSError as exc:  # it landed: never report it as not done (l-errors-r4)
        return "pushed", f"the local base record was not updated: {exc}"
    return "pushed", ""


# ------------------------------------------------------------ where it lives

NEW_REPO = "a new repo for the refs"
"""The choice offered beside the public repos when no repo of the scope is private (R7);
the prompt then asks for its OWNER/REPO."""

LEAK_WARNING = (
    "every repo in this scope is public: if a private repo's issue is later added to a "
    "batch or a wave, keeping the state ref in a public repo would leak it (fr refuses "
    "that add, R8). A new repo just for the refs, made private, avoids the refusal."
)

Ask = Callable[[str, list[str], str | None], str | None]
"""`(question, choices, warning) -> answer`: the operator's prompt, injected; None when
nothing was answered."""

_SLUG = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")


def is_private(visibility: str | None) -> bool:
    """`private` or `internal`: anything a public reader cannot see."""
    return visibility in ("private", "internal")


def decide_state_repo(
    repos: Iterable[str],
    visibility: Mapping[str, str],
    ask: Ask | None,
    *,
    declared: str | None = None,
    stealth: str | None = None,
) -> str | None:
    """Where a scope's state ref lives (R6, R7; spec 2026-11-19 R19, R20). Pure; the prompt
    is *ask*. The privacy guard (`fr.triage.privacy`) judges every push to the answer,
    whichever rule chose it (R21).

    *stealth* (the tracking repo of the stealth workspace the scope is first collected
    from, R19) wins; then *declared* (a one-repo scope's `triage.state_repo`, R20; never
    read under stealth, decision p6-stealth-ignores-declared); then:
    one repo: that repo, and no question. Several, at least one private: the operator
    picks one of the private ones. All public (a repo whose visibility is unknown counts
    as public here: it is never offered as the safe choice): the operator picks between
    a new repo for the refs and each public repo, warned of the leak. None when *ask*
    is None (non-interactive) or gives no answer: the state then stays local. An answer
    outside the choices is refused (`TriageError`)."""
    ordered = sorted(set(repos))
    if stealth is not None:
        return stealth
    if declared is not None and len(ordered) == 1:
        return declared
    if len(ordered) == 1:
        return ordered[0]
    if not ordered or ask is None:
        return None
    private = [r for r in ordered if is_private(visibility.get(r))]
    if private:
        choices, warning = private, None
        question = "Which private repo of this scope keeps its state ref?"
    else:
        choices, warning = [NEW_REPO, *ordered], LEAK_WARNING
        question = "Where does this scope keep its state ref?"
    answer = ask(question, choices, warning)
    if answer is None:
        return None
    if answer in choices and answer != NEW_REPO:
        return answer
    if warning is not None and _SLUG.fullmatch(answer) and answer != NEW_REPO:
        return answer  # the new repo's name
    raise TriageError(f"{answer!r} is not one of {', '.join(c for c in choices if c != NEW_REPO)}")
