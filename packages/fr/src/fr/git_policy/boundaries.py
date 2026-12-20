"""Recognize published results by key and payload, even across a git replay."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from fr.git_policy.push import QUIET_BRANCH, PushRefusedError, _git, _sha


@dataclass(frozen=True)
class Receipt:
    key: str
    payload: str
    owner: str
    product: str
    tree: str
    destination: str

    def trailers(self) -> str:
        return (
            f"\n\nFr-Commit: boundary\nFr-Boundary: {self.key} {self.payload} "
            f"{self.owner} {self.product} {self.tree} {self.destination}"
        )


@dataclass(frozen=True)
class Sending:
    receipt: Receipt
    product: str
    code: bool


SENDING: ContextVar[Sending | None] = ContextVar("sending_boundary", default=None)


def history(
    root: Path, rev: str, *exclude: str, owner: str = "", key: str = ""
) -> list[tuple[str, Receipt]]:
    pattern = "^Fr-Boundary: " + (key + " " if key else "")
    if owner:
        pattern += f".* {owner} "
    args = ["-1"] if owner else []
    text = _git(
        root,
        "log",
        *args,
        f"--grep={pattern}",
        "--format=%H %(trailers:key=Fr-Boundary,valueonly,separator=%x20)",
        rev,
        *exclude,
        "--",
    )
    results = []
    for line in text.splitlines():
        if not line.strip():
            continue
        commit, *fields = line.split()
        if len(fields) != 6:
            raise PushRefusedError(f"unreadable boundary receipt at {commit}")
        results.append((commit, Receipt(*fields)))
    return results


def marker(root: Path) -> Path:
    """An ack can be lost *after* git advanced the local remote-tracking ref."""
    return Path(_git(root, "rev-parse", "--absolute-git-dir").strip()) / "fr" / "publishing"


def verify_replay(root: Path, original: str, replay: str) -> None:
    """A changed parent is allowed, but never a changed path, mode or blob."""
    if original == replay:
        return

    def changes(commit: str) -> str:
        return _git(
            root,
            "diff-tree",
            "-r",
            "--raw",
            "--no-abbrev",
            "--no-commit-id",
            "--no-renames",
            "-z",
            commit,
        )

    if changes(original) != changes(replay):
        raise PushRefusedError("conflicting boundary files; inspect the replay")


def outgoing(root: Path, ref: str, tip: str = "HEAD") -> list[tuple[str, Receipt]]:
    path = marker(root)
    base = _sha(root, ref)
    remote, _, branch = ref.removeprefix("refs/remotes/").partition("/")
    # Product branches inherit receipts from any fetched branch of this remote,
    # including via a merge and in clones with no remote HEAD. Quiet is different:
    # only the shared fr destination can account for its state, never a backup ref.
    shared = branch == QUIET_BRANCH and (root / ".git").is_file()
    exclude = () if shared else ("--not", f"--remotes={remote}")
    pending = (
        [
            (sha, r)
            for sha, r in history(root, f"{base}..{tip}" if base else tip, *exclude)
            if r.destination != "local"
        ]
        if base != tip
        else []
    )
    if path.exists():
        key, _, original = path.read_text().partition(" ")
        matches = [(sha, r) for sha, r in pending if r.key == key]
        if not matches:
            matches = history(root, tip, key=key)
            pending.extend(matches)
        if len(matches) != 1 or matches[0][1].key != key or not original:
            raise PushRefusedError("unconfirmed publication has no unique local receipt")
        commit, receipt = matches[0]
        if commit != original:
            if history(root, f"{original}^!", key=key) != [(original, receipt)]:
                raise PushRefusedError("conflicting boundary receipt; inspect before retrying")
            verify_replay(root, original, commit)
    return pending


def protect(root: Path, ref: str, tip: str, *, code: bool) -> None:
    """The last check, inside the writer lock, also after each vetted replay."""
    allowed = SENDING.get()
    pending = outgoing(root, ref, tip)
    for commit, receipt in pending:
        if not allowed or receipt != allowed.receipt or code != allowed.code or commit != tip:
            raise PushRefusedError(
                f"pending boundary {receipt.key}: resume publication from its owning run first"
            )
    if allowed and len(pending) != 1:
        raise PushRefusedError("the boundary changed before publication; reconcile before retrying")
