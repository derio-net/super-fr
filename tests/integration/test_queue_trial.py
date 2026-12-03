"""A trial ahead of the build over a real bare remote (spec 2026-11-29-queue-overlap-authority
R5, R8; Design §C 2).

`fr.triage.queue_trial.trial_port` merges a waiting entry's head onto the queue's stack
target (here slot 1's combination) in a scratch worktree of the driver's clone: it returns
the paths the build would refuse, () when clean, None when git fails, and leaves every ref
the repo keeps where it was.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.triage import queue_trial
from fr.triage.errors import TriageError
from fr.triage.queue_exec import build
from fr.triage.queue_trial import TrialFailed, trial_port
from fr.triage.wave_queue import QueueAction

from tests.integration.queue_git import REPO, SCOPE, World, git, world


def _slot1(tmp_path: Path) -> tuple[World, str]:
    """PR 1 (a.txt) built into slot 1; PR 2 changes a.txt too; PR 3 only d.txt."""
    w = world(tmp_path)
    w.pr(1, {"a.txt": "one\n"})
    w.pr(2, {"a.txt": "two\n"})
    w.pr(3, {"d.txt": "delta\n"})
    w.fetch()
    (one,) = build(w.checkout, w.main(), [w.entry(1)], "merge", None, scope=SCOPE, slots=(1,),
                   scratch=w.scratch)  # fmt: skip
    w.fetch()
    return w, one.sha


def _action(head: str, base: str, batch: str = "b2") -> QueueAction:
    return QueueAction("queue-trial", REPO, "trial", entries=(batch,), batch=batch, head=head,
                       base=base, slots=(1,))  # fmt: skip


def _refs(path: Path) -> str:
    return git(path, "for-each-ref", "--format=%(refname) %(objectname)")


def test_a_head_that_conflicts_with_the_stack_target_returns_its_paths(tmp_path: Path) -> None:
    w, slot = _slot1(tmp_path)
    before = (_refs(w.origin), _refs(w.clone))
    port = trial_port(w.checkout, None)
    assert port(_action(w.head(2), slot)) == ("a.txt",)
    assert (_refs(w.origin), _refs(w.clone)) == before  # nothing pushed, no ref moved
    assert git(w.clone, "worktree", "list").count("\n") == 0  # the scratch worktree is gone


def test_a_clean_merge_returns_no_paths(tmp_path: Path) -> None:
    w, slot = _slot1(tmp_path)
    assert trial_port(w.checkout, None)(_action(w.head(3), slot, "b3")) == ()
    # against `main` (the target before slot 1 was built) PR 2 merges cleanly too
    assert trial_port(w.checkout, None)(_action(w.head(2), w.main())) == ()


def test_generated_paths_are_sorted_as_the_build_sorts_them(tmp_path: Path) -> None:
    w, slot = _slot1(tmp_path)
    port = trial_port(w.checkout, None, generated=("a.txt",), mirrors=True)
    assert port(_action(w.head(2), slot)) == ()  # a whole generated path the mirrors rewrite


def test_a_git_failure_returns_its_cause(tmp_path: Path) -> None:
    w, slot = _slot1(tmp_path)
    ghost = "0" * 39 + "1"
    for action in (_action(ghost, slot), _action(w.head(2), ghost)):
        failed = trial_port(w.checkout, None)(action)
        assert isinstance(failed, TrialFailed) and failed.reason  # l-errors-r1


def test_a_triage_error_returns_its_cause(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    w, slot = _slot1(tmp_path)

    def refuse(*args: object, **kw: object) -> list[str]:
        raise TriageError("the version source could not be read")

    monkeypatch.setattr(queue_trial, "trial_conflicts", refuse)
    failed = trial_port(w.checkout, None)(_action(w.head(2), slot))
    assert failed == TrialFailed("the version source could not be read")
