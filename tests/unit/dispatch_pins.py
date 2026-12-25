"""Helpers for quiet dispatch pins (spec 2026-12-quiet-cleanup-and-default R42, D28).

Everything is offline: origin is a local bare repo, the forge is `FakeGhClient`, the
configuration branch's protection is the captured `rules/branches/<b>` reply, and a pin
"merges" by being pushed to the bare origin's `fr-config`, as the reviewed pull request
would leave it.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from tests.unit.settings_repo import git

if TYPE_CHECKING:
    import pytest

RULES = Path(__file__).resolve().parents[1] / "fixtures" / "github_rest" / "rules"
APPROVED = json.loads((RULES / "pull-request-approved-dismiss-stale.json").read_text())
NO_PULL_REQUEST = json.loads((RULES / "no-pull-request.json").read_text())
PRODUCT = "example/work"
AUTHOR = "operator"
"""The login `FakeGhClient` authenticates as, and so the author of the issues it creates."""


def protect(monkeypatch: pytest.MonkeyPatch, gh: Any, rules: Any = APPROVED) -> None:
    """`fr-config` of the fictional `example/work` answers *rules* on *gh*."""
    from fr.config import protection

    monkeypatch.setattr(protection, "_origin_slug", lambda _root: PRODUCT)
    gh.branch_rule_replies = {(PRODUCT, "fr-config"): rules}


def on_config(work: Path, author: Path, files: dict[str, str | None]) -> None:
    """Commit *files* (None deletes) on origin's `fr-config` through *author*, as a merged
    pull request leaves it, and fetch it into *work*."""
    git(author, "fetch", "-q", "origin", "fr-config")
    git(author, "switch", "-q", "-C", "fr-config", "origin/fr-config")
    for rel, text in files.items():
        path = author / rel
        if text is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
    git(author, "add", "-A")
    git(author, "commit", "-qm", "merge pin")
    git(author, "push", "-q", "origin", "fr-config")
    git(author, "switch", "-q", "fr")
    git(work, "fetch", "-q", "origin", "fr-config")


def pin_for(work: Path, plan_name: str, runner: str = "cncd") -> Any:
    """The pin `fr apply <plan> --to <runner>` would propose now, for the product the
    bridge names (`example/work`: a local bare origin has no forge slug)."""
    from fr.placement.dispatch import QuietPlans
    from fr.placement.dispatch_pin import expected

    pushed = QuietPlans(work)
    plan = pushed.plan(Path(plan_name))
    assert plan.snapshot is not None
    plan = replace(plan, snapshot=replace(plan.snapshot, product=PRODUCT))
    return expected(pushed, plan, runner, AUTHOR)


def merge_pin(
    work: Path,
    author: Path,
    plan_name: str,
    *,
    runner: str = "cncd",
    text: str | None = None,
    **change: Any,
) -> Any:
    """Merge the pin fr would propose for *plan_name* (fields in *change* replaced, or the
    whole file *text*) onto origin's `fr-config`; the pin as proposed."""
    from fr.placement.dispatch_pin import pin_path

    pin = pin_for(work, plan_name, runner)
    path = pin_path(pin.feature, pin.plan)
    on_config(work, author, {path: replace(pin, **change).text() if text is None else text})
    return pin


def authorize_all(
    monkeypatch: pytest.MonkeyPatch, work: Path, author: Path, gh: Any, runner: str = "cncd"
) -> None:
    """Protect `fr-config` and merge the pins of both `quiet_inputs` plans for *runner*."""
    protect(monkeypatch, gh)
    for name in ("old-plan", "2026-04-two--job"):
        merge_pin(work, author, name, runner=runner)


class PinForge:
    """The pull-request seams of `fr.config.change`: every pull request opened, and an
    open one found again by its head, as the forge would; a merged one reads MERGED."""

    def __init__(self) -> None:
        self.opened: list[tuple[str, str, str]] = []
        self.merged: set[int] = set()

    def open_pr(
        self, product: object, remote: str, head: str, base: str, title: str, body: str
    ) -> str:
        self.opened.append((head, base, title))
        return f"https://example.invalid/pull/{len(self.opened)}"

    def prs_for_head(self, product: object, remote: str, head: str) -> list[dict[str, object]]:
        return [
            {
                "state": "MERGED" if n in self.merged else "OPEN",
                "url": f"https://example.invalid/pull/{n}",
                "same_repo": True,
                "base": base,
                "head_oid": "",
            }
            for n, (h, base, _) in enumerate(self.opened, 1)
            if h == head
        ]


def pin_forge(monkeypatch: pytest.MonkeyPatch) -> PinForge:
    from fr.config import change

    forge = PinForge()
    monkeypatch.setattr(change, "open_pr", forge.open_pr)
    monkeypatch.setattr(change, "prs_for_head", forge.prs_for_head)
    return forge


def merge_proposals(work: Path, forge: PinForge, *numbers: int) -> None:
    """Merge the pull requests *numbers* (1-based; default every open one) into origin's
    `fr-config`, as a reviewer merging them does, and fetch."""
    wanted = numbers or tuple(n for n in range(1, len(forge.opened) + 1) if n not in forge.merged)
    clone = work.parent / "config-merger"
    if not clone.exists():
        git(work.parent, "clone", "-q", "--branch", "fr-config", "origin.git", str(clone))
    git(clone, "fetch", "-q", "origin")
    git(clone, "reset", "-q", "--hard", "origin/fr-config")
    for n in wanted:
        head = forge.opened[n - 1][0]
        git(clone, "merge", "-q", "--no-edit", f"origin/{head}")
        forge.merged.add(n)
    git(clone, "push", "-q", "origin", "HEAD:fr-config")
    git(work, "fetch", "-q", "origin")
