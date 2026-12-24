"""An executed attempt's receipt lives in the commit that contains its result.

The key identifies a transition, not a particular git parent. Replaying a
placement commit, or composing a segment before it, preserves that identity.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from fr.artifacts.layout import layout_for
from fr.git import git_answer
from fr.git_policy.boundaries import Receipt
from fr.run.code_tree import code_tree, dirty_code_paths
from fr.run.model import RunState, RunStateError, Ticket
from fr.run.ticket_inputs import artifact, digest
from fr.workflow.artifacts import REPO_TRACKED_ARTIFACTS


def head(root: Path) -> str:
    result = git_answer(root, "rev-parse", "--verify", "HEAD")
    if result.returncode:
        raise RunStateError("cannot identify boundary HEAD")
    return result.stdout.strip()


def clean(root: Path, branch: str) -> None:
    if git_answer(root, "branch", "--show-current").stdout.strip() != branch:
        raise RunStateError("wrong product branch for boundary")
    if dirty_code_paths(root):
        raise RunStateError("uncommitted product changes; commit code before returning the unit")


def outputs(root: Path, emitted: dict[str, str]) -> list[Path]:
    """Never stage a directory recursively: an unrelated file can sit beside a plan."""
    names = emitted.keys() & REPO_TRACKED_ARTIFACTS
    if not names:
        return []
    layout = layout_for(root)
    files = []
    for name in sorted(names):
        entry = artifact(layout, name, emitted[name], legacy=False)
        if name != "plan":
            files.append(entry.path)
            continue
        for path in entry.path.iterdir():
            if path == entry.exclude:
                continue
            if path.is_file() and (
                path.name in {"_meta.yaml", "_prose.md", "ops.yaml"}
                or (path.suffix == ".yaml" and path.stem.isdecimal())
            ):
                files.append(path)
            else:
                raise RunStateError(f"unowned file in emitted plan: {path.name}")
    return files


def prepare(
    root: Path,
    state: RunState,
    returning: tuple[Ticket, str, str],
    paths: list[Path],
    originals: dict[Path, bytes | None],
) -> Receipt:
    from fr.run.evidence.suite import TREE_SEP
    from fr.run.publication import before_commit
    from fr.run.ticket_source import checkout
    from fr.run.tickets import verify_disk
    from fr.run.units import evidence_of

    ticket, owner_step, unit = returning
    verify_disk(checkout(root), state)
    clean(root, state.branch)
    destination = before_commit(root, state, paths, originals)
    product = head(root)
    tree = code_tree(root, product)
    proof = evidence_of(state.steps[owner_step], unit).get("tests", "")
    if ticket.product_changed(tree) or (
        TREE_SEP in proof and proof.rpartition(TREE_SEP)[2] != tree
    ):
        raise RunStateError("product changed while checking the result")
    layout = layout_for(root)
    key = digest((ticket.id, ticket.number, "return"))
    content = {}
    for path in paths:
        if path.is_symlink() or not path.resolve().is_relative_to(layout.root.resolve()):
            raise RunStateError("boundary cannot include a linked or foreign file")
        name = path.relative_to(layout.root).as_posix()
        content[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
    owner = digest((state.branch, state.run))
    return Receipt(
        key, digest((key, owner, product, tree, content)), owner, product, tree, destination
    )
