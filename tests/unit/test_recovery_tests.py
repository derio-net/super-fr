"""The checks a recovery brief asks for, by the repo's test policy (spec
2026-12-batch-handback-test-policy R2-R5, R7, R8).

The conflict brief (its base and its slot form), the carry brief and the red-CI brief are
rendered with no policy, under `tests: ci` with a fast tier, and under `tests: ci` without one.
With no policy each is byte for byte the text captured before the change
(`fixtures/recovery_briefs`, whose README says how).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fr.run.ci_evidence import SuitePolicy
from fr.settle.managed import MANAGED_SENTENCE, MERGE_TARGET_CI_SENTENCE, MERGE_TARGET_SENTENCE
from fr.triage.batch_dispatch import NO_APPROVAL_LINE
from fr.triage.model import Batch

CAPTURED = Path(__file__).resolve().parent / "fixtures" / "recovery_briefs"
TIER = "uv run pytest --fr-scope origin/main --fr-scope-budget 120 -q"
WITH_TIER = SuitePolicy("ci", TIER)
NO_TIER = SuitePolicy("ci", None)
SLOT = "2" * 40
RENEW = "fr run reshape <run-id> --reopen-debug --yes"


def _batch(skill: str | None = None) -> Batch:
    batch = Batch.model_validate({"id": "b1", "title": "Fix it", "ids": ["super-fr#1"]})
    return batch if skill is None else batch.model_copy(update={"skill": skill})


def _conflict(tests: SuitePolicy | None, batch: Batch) -> str:
    from fr.triage.queue_handback import conflict_brief

    return conflict_brief(
        batch, tests=tests, pr=101, head="h1", paths=("src/a.py",), branch="feat/batch-b1",
        base="origin/main", mirrors=(),
    )  # fmt: skip


def _slot(tests: SuitePolicy | None, batch: Batch) -> str:
    from fr.triage.queue_handback import conflict_brief

    return conflict_brief(
        batch, tests=tests, pr=101, head="h1", paths=("src/a.py",), branch="feat/batch-b1",
        base="origin/main", mirrors=(), onto=SLOT, onto_ref="fr-queue/s/slot-2",
    )  # fmt: skip


def _carry(tests: SuitePolicy | None, batch: Batch) -> str:
    from fr.triage.queue_handback import carry_brief

    return carry_brief(
        batch, tests=tests, pr=101, head="h1", reset="r1", carried=("c1",), onto="m1",
        onto_ref="origin/main", branch="feat/batch-b1",
    )  # fmt: skip


def _red(tests: SuitePolicy | None, batch: Batch) -> str:
    from fr.triage.queue_handback import red_brief

    return red_brief(batch, tests=tests, pr_url="https://x/pull/101", head="h1", checks=["test"])


BRIEFS: dict[str, Callable[[SuitePolicy | None, Batch], str]] = {
    "conflict": _conflict,
    "slot": _slot,
    "carry": _carry,
    "red": _red,
}
CI = [pytest.param(WITH_TIER, id="ci-tier"), pytest.param(NO_TIER, id="ci-no-tier")]


@pytest.mark.parametrize("name", BRIEFS)
def test_with_no_policy_each_brief_is_todays_text(name: str) -> None:
    assert BRIEFS[name](None, _batch()) == (CAPTURED / f"{name}.txt").read_text()


@pytest.mark.parametrize("name", BRIEFS)
def test_with_a_tier_the_covering_tests_come_first_then_the_tier_once_and_whole(
    name: str,
) -> None:
    text = BRIEFS[name](WITH_TIER, _batch())

    assert text.count(TIER) == 1
    assert f"`{TIER}`" in text  # one command, whole, as the worker types it
    assert "tests that cover" in text.partition(TIER)[0]
    assert "Run the test suite" not in text and "run the test suite" not in text


@pytest.mark.parametrize("name", BRIEFS)
@pytest.mark.parametrize("tests", CI)
def test_a_ci_brief_says_ci_is_the_evidence_and_the_checks_are_advisory(
    name: str, tests: SuitePolicy
) -> None:
    text = BRIEFS[name](tests, _batch())

    assert "advisory" in text and "prove neither delivery nor landing" in text
    assert "CI on the pushed head is the full-suite evidence" in text
    assert "do not run the full suite locally" in text
    # R4's one exception is the case R7's shared sentence names, so the two never disagree
    case = "keeps reporting the old base"
    assert case in text.partition("do not run the full suite locally")[2].partition(".")[0]
    assert case in MERGE_TARGET_CI_SENTENCE.partition("full-suite log")[0]
    assert "Run the test suite" not in text and "run the test suite" not in text


@pytest.mark.parametrize("name", BRIEFS)
def test_without_a_tier_the_brief_asks_for_the_covering_tests_and_nothing_broader(
    name: str,
) -> None:
    text = BRIEFS[name](NO_TIER, _batch())

    assert "tests that cover" in text
    assert "The repo names no fast tier, so run nothing broader." in text
    assert "fast tier:" not in text


@pytest.mark.parametrize("name", BRIEFS)
@pytest.mark.parametrize("tests", CI)
def test_a_ci_brief_names_the_newer_run_before_the_local_log(name: str, tests: SuitePolicy) -> None:
    text = BRIEFS[name](tests, _batch())

    assert text.count(MERGE_TARGET_CI_SENTENCE) == 1 and MERGE_TARGET_SENTENCE not in text
    route = MERGE_TARGET_CI_SENTENCE.partition("because the base moved, ")[2]
    assert 0 < route.index("newer pull-request run") < route.index("full-suite log")
    assert "also reports the new base" in route


def test_the_two_shared_sentences_share_their_first_part() -> None:
    first = MERGE_TARGET_SENTENCE.partition("If `deliver` refuses")[0]

    assert first.startswith("Merge the target branch into this PR only for a named blocker")
    assert MERGE_TARGET_CI_SENTENCE.startswith(first)
    assert "queue" not in MERGE_TARGET_CI_SENTENCE


def _kept(text: str) -> list[str]:
    """*text*'s lines but the ones the policy words: the check step (step 5 of a conflict or
    a carry), the red check line and the shared sentence."""
    from fr.triage.recovery_tests import red_check

    worded = {MERGE_TARGET_SENTENCE, MERGE_TARGET_CI_SENTENCE}
    worded |= {line for t in (WITH_TIER, NO_TIER) for line in red_check(t)}
    return [line for line in text.splitlines() if not line.startswith("5. ") and line not in worded]


@pytest.mark.parametrize("name", BRIEFS)
@pytest.mark.parametrize("tests", CI)
@pytest.mark.parametrize("skill", [None, "debug"])
def test_nothing_but_the_checks_and_the_shared_sentence_changes(
    name: str, tests: SuitePolicy, skill: str | None
) -> None:
    """R8: the merge target, the push and `--force-with-lease` lines, a debug batch's renewal,
    the managed sentence and the approval line are the same in every mode."""
    batch = _batch(skill)
    today, ci = BRIEFS[name](None, batch), BRIEFS[name](tests, batch)

    for line in (MANAGED_SENTENCE, NO_APPROVAL_LINE):
        assert line in today.splitlines() and line in ci.splitlines()
    assert (RENEW in ci) == (RENEW in today) == (skill == "debug")
    assert _kept(ci) == _kept(today)
    assert len(ci.splitlines()) - len(today.splitlines()) == (1 if name == "red" else 0)


def test_the_carry_brief_keeps_its_merge_and_its_lease() -> None:
    today, ci = _carry(None, _batch()), _carry(WITH_TIER, _batch())

    lease = next(line for line in today.splitlines() if "--force-with-lease" in line)
    assert lease in ci.splitlines()
    assert (
        "`git merge m1` (origin/main, the commit `main` becomes when the entries ahead land)" in ci
    )


def test_red_brief_is_still_importable_from_batch_dispatch() -> None:
    from fr.triage import batch_dispatch, queue_handback

    assert batch_dispatch.red_brief is queue_handback.red_brief
