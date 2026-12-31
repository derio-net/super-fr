"""What a proof or an attestation of an op that names rows is bound to (spec
2026-12-batch-premerge-ops-coverage R11, R15).

`attest` and `prove` record, for such an op, the PR head they were made on, the digest of the
op's definition, and the harness and model that walked its rows. The head is the merge base of
the ops workspace's HEAD and the feature's branch: the PR commit the workspace was cut from,
below fr's evidence commits. When it cannot be told, nothing is recorded: a proof that names no
head never counts (`fr.ops.evidence.unbound`).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fr.ops.load import LoadedOp
    from fr.ops.source import OpsSource
    from fr.run.model import RunState

OPERATOR = ("operator", "human")
"""The walker of a proof or an attestation when no harness is named (R11)."""
PROBE_HARNESS = "fr-ops-probe"
"""The walker of a check that passed: `fr-ops-probe` and `op:<id>` (R11)."""


class BindingError(ValueError):
    """What a proof is bound to cannot be told; nothing is recorded."""


@dataclass(frozen=True)
class Binding:
    """The four `op` entry lines of a record bound to what it proved."""

    head: str
    text: str
    harness: str
    model: str

    def fields(self) -> dict[str, str]:
        return {"head": self.head, "text": self.text, "harness": self.harness, "model": self.model}


def run_of(source: OpsSource) -> RunState:
    """The run whose ops *source* reads: the run it names, else the one run that emitted its
    plan."""
    from fr.artifacts.layout import layout_for
    from fr.run.model import RunStateError, parse_run_state
    from fr.settings import SettingsError
    from fr.verification.exit import run_plan_dir

    if source.run is not None:
        return source.run
    assert source.plan_dir is not None
    found: dict[str, RunState] = {}
    try:
        layout = layout_for(source.root, read_only=True)
        held = layout.held("run")
    except (SettingsError, OSError) as exc:
        raise BindingError(f"the runs here cannot be read: {exc}") from exc
    want = source.plan_dir.resolve()
    unread: list[str] = []
    for name, path in held.items():
        try:
            state = parse_run_state(path.read_text())
            plan = run_plan_dir(source.root, state, layout=layout)
        except (RunStateError, OSError, ValueError) as exc:
            unread.append(f"{name} ({exc})")  # unknown is never "not this plan's run"
            continue
        if plan is not None and plan.resolve() == want:
            found[state.run] = state
    if len(found) == 1 and not unread:
        return next(iter(found.values()))
    which = ", ".join(sorted(found)) or "none"
    said = f"; runs that cannot be read: {', '.join(unread)}" if unread else ""
    name = ", ".join(f"`--run {r}`" for r in sorted(found)) or "`--run <id>`"
    raise BindingError(
        f"which run's PR the plan {source.selector} proves cannot be told (runs: {which}"
        f"{said}): name the run with {name} beside the plan"
    )


def pr_head(root: Path, branch: str) -> str:
    """The merge base of *root*'s HEAD and the feature's *branch* (its remote-tracking ref, else
    the local branch): the PR commit the ops workspace was cut from. Raises `BindingError` when
    git cannot tell it."""
    from fr.git import GitUnavailableError, git_answer

    try:
        for ref in (f"refs/remotes/origin/{branch}", f"refs/heads/{branch}"):
            if git_answer(root, "rev-parse", "--verify", "--quiet", ref).returncode != 0:
                continue
            base = git_answer(root, "merge-base", "HEAD", ref)
            sha = base.stdout.strip()
            if base.returncode == 0 and sha:
                return sha
            raise BindingError(
                f"HEAD and the feature's branch {branch} share no commit here (a shallow "
                f"clone?): `git fetch --unshallow origin {branch}`"
            )
    except GitUnavailableError as exc:
        raise BindingError(f"git cannot be read: {exc}") from exc
    raise BindingError(
        f"the feature's branch {branch} is not here: `git fetch origin {branch}:{branch}`"
    )


def bind(source: OpsSource, lo: LoadedOp, harness: str, model: str) -> Binding | None:
    """What a proof or an attestation of *lo* is bound to; None for an op that names no row,
    whose record keeps today's rule. Raises `BindingError` when the PR head cannot be told."""
    from fr.ops.trust import op_text

    if not lo.op.rows:
        return None
    head = pr_head(source.root, run_of(source).branch)
    return Binding(head=head, text=op_text(lo.op), harness=harness, model=model)
