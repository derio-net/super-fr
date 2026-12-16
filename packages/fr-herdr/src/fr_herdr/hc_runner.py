"""`HerdrCoreRunner` — run-unit work in herdr-core (hc) terminals (spec
2026-12-herdr-core-runner).

The `herdr` runner's counterpart for a host that runs hc: one terminal per item, a login
shell the harness is started in, found again by name and `fr_item` label.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fr_dispatch.work_item import WorkItem


class HerdrCoreRunner:
    """The herdr-core runner: takes `unit="run"` items for claude, opencode and omp."""

    name = "herdr-core"
    capabilities: frozenset[str] = frozenset({"git", "tests", "scm", "devcontainer"})
    units: frozenset[str] = frozenset({"run"})

    @classmethod
    def from_env(cls) -> HerdrCoreRunner:
        """Built from the environment alone (`fr_dispatch.registry.load_runner`)."""
        return cls()

    def refresh(self) -> None:
        return None  # no cache

    def slot_budget(self) -> int:
        return 1

    def preflight(self, items: Sequence[WorkItem]) -> str | None:
        return None
