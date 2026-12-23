"""Where one decision reads its inputs: a checkout, or one published commit of each branch."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.git import git_answer

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout
    from fr.run.model import RunState
    from fr.workflow.model import WorkflowManifest


@dataclass(frozen=True)
class TicketSource:
    """*root*: the product repository git objects are read from; *layout*: the artifacts;
    *head* and *branch*: the product commit and the branch it stands on (an empty head is
    unreadable); *config_root*: where the workflow shape and the settings are read; *published*:
    a copy of published commits rather than a checkout; *origin*: the origin's branches, when
    they were asked for."""

    root: Path
    layout: Layout
    head: str
    branch: str
    config_root: Path
    published: bool = False
    origin: frozenset[str] | None = None

    def load(self, run: str) -> RunState:
        from fr.run.model import load_run_state

        return load_run_state(self.root, run, read_only=True, layout=self.layout)

    def manifest(self, state: RunState) -> WorkflowManifest:
        from fr.run.steps import resolve_manifest_for_state

        return resolve_manifest_for_state(self.config_root, state)

    def on_origin(self, branch: str) -> bool | None:
        """Whether the origin has *branch*; None when its branches were not asked for."""
        return None if self.origin is None else branch in self.origin


def checkout(root: Path, *, origin: frozenset[str] | None = None) -> TicketSource:
    """The checkout at *root* as it stands: today's reads."""
    from fr.artifacts.layout import layout_for

    root = Path(root)
    layout = layout_for(root, read_only=True)
    head = git_answer(root, "rev-parse", "--verify", "HEAD").stdout.strip()
    branch = git_answer(root, "branch", "--show-current").stdout.strip()
    return TicketSource(root, layout, head, branch, root, origin=origin)
