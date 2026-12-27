"""A trial ahead of the build over a real bare remote (spec 2026-11-29-queue-overlap-authority
R5, R8; Design §C 2).

`fr.triage.queue_trial.trial_port` merges a waiting entry's head onto the queue's stack
target (here slot 1's combination) in a scratch worktree of the driver's clone: it returns
the paths the build would refuse, () when clean, None when git fails, and leaves every ref
the repo keeps where it was.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fr.triage import queue_trial
from fr.triage.errors import TriageError
from fr.triage.gitseam import GitError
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


# ---------------------------------------- a release's own trials (gates-and-queue R52, R53a)


def _now() -> object:
    from datetime import UTC, datetime

    return datetime(2026, 12, 17, tzinfo=UTC)


def test_a_release_only_train_is_recorded_pushed_and_lands_alone(tmp_path: Path) -> None:
    from fr.triage.queue_exec import slot_ref
    from fr.triage.queue_release_exec import build_release_train, land_release

    from tests.integration.test_queue_build import _release_world, _run

    w = _release_world(tmp_path)
    base, seen = w.main(), []
    release = build_release_train(w.checkout, base, scope=SCOPE, scratch=w.scratch, run=_run(),
                                  slot=1, lease=None, now=_now, record=seen.append)  # fmt: skip
    assert release is not None and release.version == "1.0.0"
    assert w.remote(slot_ref(SCOPE, 1)) == release.sha
    assert git(w.origin, "rev-list", "--parents", "-1", release.sha).split()[1:] == [base]
    assert [(e.kind, e.base, e.release) for e in seen] == [("release_train", base, release)]
    landed: list = []
    result = land_release(w.checkout, default="main", base=base, release=release.sha,
                          lease=None, record=landed.append, now=_now)  # fmt: skip
    assert result.outcome == "landed" and w.main() == release.sha
    assert [(e.main, e.entries) for e in landed] == [(release.sha, [])]


def test_a_release_commit_not_on_main_is_never_landed(tmp_path: Path) -> None:
    from fr.triage.queue_release_exec import land_release

    from tests.integration.test_queue_build import _built_on, _release_world

    w = _release_world(tmp_path)
    (merge,) = _built_on(w, w.main(), [2])  # a merge commit: two parents, not one on main
    result = land_release(w.checkout, default="main", base=w.main(), release=merge.sha,
                          lease=None, record=lambda e: None, now=_now)  # fmt: skip
    assert result.outcome == "held" and w.main() != merge.sha


def test_an_asked_number_the_program_does_not_make_builds_nothing(tmp_path: Path) -> None:
    from fr.triage.queue_exec import ReleaseAnswerError, slot_ref
    from fr.triage.queue_release_exec import build_release_train

    from tests.integration.test_queue_build import _release_world, _run

    w = _release_world(tmp_path)
    seen: list = []
    with pytest.raises(ReleaseAnswerError, match="not the asked 9.9.9"):
        build_release_train(w.checkout, w.main(), scope=SCOPE, scratch=w.scratch, run=_run(),
                            slot=1, lease=None, now=_now, record=seen.append,
                            version="9.9.9")  # fmt: skip
    assert seen == [] and w.checkout.remote_sha(slot_ref(SCOPE, 1)) is None


def test_an_asked_number_the_program_answers_none_to_ends_the_ask(tmp_path: Path) -> None:
    """Lens l-tests-r13: an ask that never ends would hold every train of pull requests."""
    from fr.triage.queue_exec import ReleaseAnswerError
    from fr.triage.queue_release_exec import build_release_train

    from tests.integration.test_queue_build import _run

    w = world(tmp_path)
    w.move_main({"scripts/rel.py": 'print(\'{"schema": 1, "release": "none"}\')\n'})
    w.fetch()
    with pytest.raises(ReleaseAnswerError, match="made no release 9.9.9"):
        build_release_train(w.checkout, w.main(), scope=SCOPE, scratch=w.scratch, run=_run(),
                            slot=1, lease=None, now=_now, record=lambda e: None,
                            version="9.9.9")  # fmt: skip


def test_the_landing_slots_release_is_computed_again_before_the_push(tmp_path: Path) -> None:
    """R53a: the same inputs give the same release; changed ones are said, and land nothing."""
    from fr.triage.queue_release import ReleaseInputs
    from fr.triage.queue_release_exec import release_changed

    from tests.integration.test_queue_build import _built_on, _release_world, _run

    w = _release_world(tmp_path)
    (two,) = _built_on(w, w.main(), [2], release=_run())
    assert two.release is not None
    same = release_changed(w.checkout, scratch=w.scratch, scope=SCOPE, run=_run(),
                           main=w.main(), combo_sha=two.sha, tested=two.release,
                           upto=[w.entry(2)], at=_now())  # fmt: skip
    assert same == ""
    from fr.triage.queue_exec import ReleaseRun

    base_run = _run()

    def inputs(entries: object) -> ReleaseInputs:
        known = base_run.inputs(entries)  # type: ignore[arg-type]
        return replace(known, merged=[{"number": 9, "labels": [], "headRefName": "x"}])

    more = ReleaseRun(program=base_run.program, inputs=inputs)
    changed = release_changed(w.checkout, scratch=w.scratch, scope=SCOPE, run=more,
                              main=w.main(), combo_sha=two.sha, tested=two.release,
                              upto=[w.entry(2)], at=_now())  # fmt: skip
    assert "1.0.2" in changed and "1.0.1" in changed


def test_inputs_that_cannot_be_read_are_no_changed_release(tmp_path: Path) -> None:
    """Review p1-r11: a failed read waits; a fragment that is not the approved one was read, and
    is a difference."""
    from fr.gh import GhError
    from fr.triage.queue_exec import ReleaseRun, ReleaseUnreadError
    from fr.triage.queue_release import ReleaseMovedError, ReleaseProgramError
    from fr.triage.queue_release_exec import release_changed

    from tests.integration.test_queue_build import _built_on, _release_world, _run

    w = _release_world(tmp_path)
    (two,) = _built_on(w, w.main(), [2], release=_run())
    assert two.release is not None
    tested = two.release

    def again(error: Exception) -> str:
        def inputs(entries: object) -> Any:
            raise error

        run = ReleaseRun(program=_run().program, inputs=inputs)
        return release_changed(w.checkout, scratch=w.scratch, scope=SCOPE, run=run,
                               main=w.main(), combo_sha=two.sha, tested=tested,
                               upto=[w.entry(2)], at=_now())  # fmt: skip

    for error in (ReleaseProgramError("PR #2: the push log is cut"), GhError("HTTP 502")):
        with pytest.raises(ReleaseUnreadError, match=str(error)):
            again(error)
    assert "is not the one approved" in again(ReleaseMovedError("PR #2 is not the one approved"))


@pytest.mark.parametrize("error", [GitError("the disk hung up"), OSError("no space left")])
def test_a_git_or_disk_failure_at_the_landing_is_no_changed_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """l-tests-r5: the tested train waits, it does not end."""
    from fr.triage import queue_release_exec
    from fr.triage.queue_exec import ReleaseUnreadError

    from tests.integration.test_queue_build import _release_world, _run

    w = _release_world(tmp_path)

    def fails(*args: Any) -> Any:
        raise error

    monkeypatch.setattr(queue_release_exec, "export_program", fails)
    with pytest.raises(ReleaseUnreadError, match=str(error)):
        queue_release_exec.release_changed(
            w.checkout, scratch=w.scratch, scope=SCOPE, run=_run(), main=w.main(),
            combo_sha=w.main(), tested=None, upto=[w.entry(2)], at=_now(),
        )  # fmt: skip


def test_notes_ignore_where_the_fragments_were_read() -> None:
    from fr.triage.queue_release_exec import notes_of

    one = "release: v1.0.0\n\nMinor changes:\n- a\n\nfr-commit: aaa\nlast-final: v0.9.0"
    two = one.replace("fr-commit: aaa", "fr-commit: bbb")
    assert notes_of(one) == notes_of(two) != notes_of(one.replace("- a", "- b"))


def test_a_recorded_release_whose_tree_is_not_the_programs_is_refused(tmp_path: Path) -> None:
    """Security review (phase 10): the release sha comes from the queue record, which anyone
    who can push the state branch can write. A planted commit on main with the right message
    but an extra file is not the program's release: refused, never landed."""
    from fr.triage.queue_release_exec import ReleaseTamperedError, release_changed

    from tests.integration.test_queue_build import _release_world, _run

    w = _release_world(tmp_path)
    base = w.main()
    real = build_release_only(w)
    git(w.clone, "checkout", "-q", real.sha)
    (w.clone / "evil.txt").write_text("not a release\n")
    git(w.clone, "add", "evil.txt")
    git(w.clone, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "-c",
        "commit.gpgsign=false", "commit", "-q", "--amend", "--no-edit")  # fmt: skip
    planted = git(w.clone, "rev-parse", "HEAD").strip()
    git(w.clone, "checkout", "-q", "--detach", base)
    from fr.triage.model import QueueSlotRelease

    tested = QueueSlotRelease(sha=planted, kind=real.kind, version=real.version)
    with pytest.raises(ReleaseTamperedError, match="tree"):
        release_changed(w.checkout, scratch=w.scratch, scope=SCOPE, run=_run(), main=base,
                        combo_sha=base, tested=tested, upto=[], at=_now())  # fmt: skip
    assert w.main() == base


def build_release_only(w: World) -> Any:
    from fr.triage.queue_release_exec import build_release_train

    from tests.integration.test_queue_build import _run

    release = build_release_train(w.checkout, w.main(), scope=SCOPE, scratch=w.scratch,
                                  run=_run(), slot=1, lease=None, now=_now,
                                  record=lambda e: None)  # fmt: skip
    assert release is not None
    return release


def test_a_landed_release_waiting_for_its_tag_is_not_owed_again(tmp_path: Path) -> None:
    """Review p10-r7: until the release workflow tags it, a landed release commit is pending
    tagging, not owed: an idle pass builds no second release train (and runs no program)."""
    from fr.triage.queue_release_exec import build_release_train, land_release, waits_for_tag

    from tests.integration.test_queue_build import _release_world, _run

    w = _release_world(tmp_path)
    base = w.main()
    assert waits_for_tag(w.checkout, base) == ""
    release = build_release_train(w.checkout, base, scope=SCOPE, scratch=w.scratch, run=_run(),
                                  slot=1, lease=None, now=_now, record=lambda e: None)  # fmt: skip
    assert release is not None
    land_release(w.checkout, default="main", base=base, release=release.sha, lease=None,
                 record=lambda e: None, now=_now)  # fmt: skip
    w.checkout.refresh_remote_branch("main")
    said = waits_for_tag(w.checkout, w.main())
    assert release.version in said and "tag" in said


@pytest.mark.parametrize("subject", ["release: v1.0.1 tidy-up (#7)", "release: v1.0.1-rc.1x",
                                     "release: version notes"])  # fmt: skip
def test_a_commit_only_titled_like_a_release_does_not_stall_an_owed_release(
    tmp_path: Path, subject: str
) -> None:
    """Review t8-a3, t8's probe flipped: a PR squashed under a title that starts `release: v`
    is no release commit. Only the exact subject `release: vX.Y.Z[-rc.N]` waits for a tag, so
    a real change after it still makes a release owed (R52)."""
    from fr.triage.queue_release_exec import waits_for_tag

    w = world(tmp_path)
    git(w.seed, "tag", "v1.0.0", w.main())
    git(w.seed, "push", "--quiet", "origin", "v1.0.0")
    w.move_main({"a.txt": "a\n"}, message=subject)
    w.move_main({"b.txt": "b\n"}, message="feat: a real change (#8)")
    w.fetch()
    assert waits_for_tag(w.checkout, w.main()) == ""
    w.move_main({"c.txt": "c\n"}, message="release: v1.0.1")
    w.fetch()
    assert "release 1.0.1 at" in waits_for_tag(w.checkout, w.main())
