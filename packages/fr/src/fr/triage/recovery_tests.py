"""The checks a recovery brief asks for, by the repo's test policy (spec
2026-12-batch-handback-test-policy R2-R7).

The conflict, carry and red-CI briefs of the wave driver read the policy of the pull request's
repo through `fr.run.ci_evidence.suite_policy`, the reader of the phase and `deliver` briefs;
this module words what it says. With no policy (a repo without `tests: ci`, or one whose
configuration branch is unprotected) every brief keeps today's text. Pure: no I/O, and no
command module, `fr_dispatch` or `typer`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fr.settle.managed import MERGE_TARGET_CI_SENTENCE, MERGE_TARGET_SENTENCE
from fr.triage.errors import TriageError

if TYPE_CHECKING:
    from fr.run.ci_evidence import SuitePolicy

ADVISORY = (
    "These checks are advisory and prove neither delivery nor landing: CI on the pushed head "
    "is the full-suite evidence, so do not run the full suite locally, unless the forge keeps "
    "reporting the old base after a push (see below)."
)
"""R4: what a local check proves under `tests: ci`, and the one case (R7's) for a local suite."""

HELD = "its hand-back is held"
"""The words of a hand-back the driver holds because the policy cannot be read (R6)."""


class PolicyUnreadError(TriageError):
    """*repo*'s test policy cannot be read (`CiEvidenceRefused`, a tier whose base git cannot
    name): the hand-back is held, nothing sent or recorded, and tried again on a later pass
    (R6). *reason* is fr's, the forge's or git's words, which may vary for one cause (a request
    id, a time); *cause* is stable, what "said once" is keyed by. *where* is the clone read."""

    def __init__(self, repo: str, reason: str, *, cause: str, where: str) -> None:
        self.repo = repo
        self.reason = reason
        self.cause = cause
        super().__init__(f"{repo}'s test policy cannot be read in {where}: {reason}")


def held_handback(exc: PolicyUnreadError | None = None) -> str:
    """The held hand-back's words: with *exc*, its reason and the retry; without (an ejection
    whose reason was said already), the hold alone."""
    if exc is None:
        return HELD
    return f"{HELD}: {exc}; tried again on a later pass"


def _last(tests: SuitePolicy) -> str:
    """R2, R3: the fast tier, last, as one command; or that there is none."""
    if tests.fast_tier is None:
        return "The repo names no fast tier, so run nothing broader."
    return f"Then, last, run the repo's fast tier: `{tests.fast_tier}`."


def merge_check(tests: SuitePolicy | None) -> str:
    """The check after a merge, the conflict brief's step 5 and the end of the carry
    brief's: today's whole suite with no policy, else the covering tests, then the tier."""
    if tests is None:
        return "Run the test suite, and fix what the merge broke."
    return (
        "Run the tests that cover what you changed or resolved, and fix what the merge broke. "
        f"{_last(tests)} {ADVISORY}"
    )


def red_check(tests: SuitePolicy | None) -> tuple[str, ...]:
    """The red-CI brief's check line: none with no policy (its text of today asks for no
    tests), else the covering tests before the push, then the tier."""
    if tests is None:
        return ()
    return (f"Before you push, run the tests that cover the fix. {_last(tests)} {ADVISORY}",)


def target_sentence(tests: SuitePolicy | None) -> str:
    """R7: the shared sentence on merging the target branch; under `tests: ci` it names the
    newer pull-request run first."""
    return MERGE_TARGET_SENTENCE if tests is None else MERGE_TARGET_CI_SENTENCE
