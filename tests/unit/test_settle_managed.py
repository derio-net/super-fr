"""Driver-managed branches (spec 2026-11-23-pr-readiness-wait R5)."""

from __future__ import annotations

from pathlib import Path

import fr.settle.managed as managed_mod
import pytest
from fr.settle.managed import driver_managed


@pytest.mark.parametrize(
    "branch",
    [
        "feat/batch-x",
        "fix/batch-x",
        "chore/closeout-2026-11-23-1",
        "chore/closeout-feat-batch-x",
        "chore/closeout-fix-batch-x",
        "chore/triage-state-s-wave-2",
        "chore/ops-p",
    ],
)
def test_a_driver_branch_is_managed(branch: str) -> None:
    assert driver_managed(branch)


@pytest.mark.parametrize(
    "branch",
    [
        "chore/archive-p",
        "chore/closeout-2026-11-23-feat-x",
        "feat/other",
        "fix/other",
        "main",
        "",
    ],
)
def test_any_other_branch_is_not_managed(branch: str) -> None:
    assert not driver_managed(branch)


def test_managed_names_no_prefix_of_its_own() -> None:
    source = Path(managed_mod.__file__).read_text()
    for literal in (
        "feat/batch-",
        "fix/batch-",
        "chore/closeout-",
        "chore/triage-state-",
        "chore/ops-",
        "batch-",
    ):
        assert literal not in source, literal


# ---- the driver briefs carry the managed sentence (R5) -----------------------------


def _driver_briefs() -> dict[str, str]:
    import yaml
    from fr.triage.batch_dispatch import (
        archive_conflict_brief,
        conflict_brief,
        red_brief,
        render_brief,
    )
    from fr.triage.model import Facts, Issue, Judgements
    from fr.triage.queue_handback import carry_brief

    repo = "derio-net/super-fr"
    judgements = Judgements.model_validate(
        yaml.safe_load(
            "schema: 2\nranked_at: 2026-11-23\ntiers:\n  - {n: 1, title: Now}\n"
            "issues:\n  super-fr#1: {tier: 1}\n"
            "batches:\n  - id: b1\n    title: one\n    ids: ['super-fr#1']\n"
            "    launch: {runner: fake, harness: claude, model: claude-opus-5-5}\n"
        )
    )
    facts = Facts(
        viewer="operator",
        schema=3,
        scope="derio-net--super-fr",
        kind="repo",
        collected_at="2026-11-23T12:00:00+00:00",
        repos=[repo],
        issues=[
            Issue(
                repo=repo,
                number=1,
                title="t",
                state="open",
                url=f"https://github.com/{repo}/issues/1",
                author_association="OWNER",
            )
        ],
    )
    b = judgements.batches[0]
    return {
        "batch": render_brief(
            b, judgements, facts, repo=repo, closing_refs=["Closes #1"], reserved_version=None
        ),
        "red": red_brief(b, tests=None, pr_url="https://x/pull/1", head="abc", checks=["lint"]),
        "conflict": conflict_brief(
            b,
            tests=None,
            pr=1,
            head="abc",
            paths=("a.py",),
            branch="feat/batch-b1",
            base="origin/main",
            mirrors=(),
        ),  # fmt: skip
        "archive": archive_conflict_brief(b, pr=2, head="abc", branch="c/a", base="origin/main"),
        "carry": carry_brief(
            b,
            tests=None,
            pr=1,
            head="abc",
            reset="def",
            carried=("c1",),
            onto="m1",
            onto_ref="main",
            branch="feat/batch-b1",
        ),  # fmt: skip
    }


@pytest.mark.parametrize("name", ["batch", "red", "conflict", "archive", "carry"])
def test_every_driver_brief_carries_the_managed_sentence(name: str) -> None:
    from fr.settle.managed import MANAGED_SENTENCE

    assert MANAGED_SENTENCE in _driver_briefs()[name]


@pytest.mark.parametrize("name", ["batch", "red", "conflict", "archive", "carry"])
def test_every_driver_brief_says_when_to_merge_the_target_branch(name: str) -> None:
    """queue-delivery-evidence R12: a worker merges the target only for a named blocker;
    being behind is none."""
    from fr.settle.managed import MERGE_TARGET_SENTENCE

    brief = _driver_briefs()[name]
    assert brief.count(MERGE_TARGET_SENTENCE) == 1
    for blocker in ("a conflict", "an upstream fix", "an integration failure"):
        assert blocker in MERGE_TARGET_SENTENCE
    assert "Being behind" in MERGE_TARGET_SENTENCE and "its own checks" in MERGE_TARGET_SENTENCE


def test_the_merge_sentence_is_true_where_no_queue_proves_the_landing() -> None:
    """queue-delivery-evidence p1b-r7: every brief carries it, also in a repo with
    `queue.ci: none`; and it names the way to fresh proof under the current-base rule."""
    from fr.settle.managed import MERGE_TARGET_SENTENCE

    assert "queue" not in MERGE_TARGET_SENTENCE
    route = MERGE_TARGET_SENTENCE.partition("because the base moved, ")[2]
    assert "fetch the target" in route and "newer pull-request run" in route
    # l-docs-accuracy-r1: the log leads, and the run must report the new base too
    assert 0 < route.index("full-suite log") < route.index("tests: ci")
    assert "also reports the new base" in route
