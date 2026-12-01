"""Deliberate failure, staged for the post-merge walk of super-fr#1825 (driver red-CI hand-back).

The operator's coordinating session pushed this to prove the driver hands a red batch PR back
to its session. Fix: delete this file and push. Nothing else in the PR is wrong.
"""


def test_staged_red_for_the_1825_walk() -> None:
    raise AssertionError("staged red for the #1825 walk: delete tests/unit/test_staged_red_1825.py")
