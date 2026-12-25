"""The queue's git failures, told apart (lens fix round, l-errors-*): a remote's refusal, a
failed connection and a push that landed before its connection died are three things, over
a real bare remote."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from fr.triage import gitseam
from fr.triage.gitseam import GitError, PushRefusedError, TransientPushError
from fr.triage.queue_exec import build, land_push, landings_of

from tests.integration.queue_git import SCOPE, World, git, world


def _two(tmp_path: Path) -> tuple[World, list]:  # type: ignore[type-arg]
    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"}, title="Add bravo")
    w.fetch()
    built = build(w.checkout, w.main(), [w.entry(1)], "merge", None,  # type: ignore[arg-type]
                  scope=SCOPE, slots=(1,), scratch=w.scratch)  # fmt: skip
    return w, built


def _drop_the_connection(monkeypatch: pytest.MonkeyPatch, *, after_landing: bool) -> None:
    real = gitseam.git

    def flaky(args: list[str], cwd: Path) -> str:
        if args[:1] == ["push"]:
            if after_landing:
                real(args, cwd)
            raise GitError("fatal: the remote end hung up unexpectedly")
        return real(args, cwd)

    monkeypatch.setattr(gitseam, "git", flaky)


def test_a_push_the_remote_rejected_is_a_refusal_and_holds(tmp_path: Path) -> None:
    w, built = _two(tmp_path)
    hook = w.origin / "hooks" / "pre-receive"
    hook.write_text('#!/bin/sh\necho "denied by policy" >&2\nexit 1\n')
    hook.chmod(0o755)
    with pytest.raises(PushRefusedError):
        w.checkout.push_leased([(built[0].sha, "refs/heads/main")],
                               {"refs/heads/main": built[0].base}, atomic=True)  # fmt: skip
    result = land_push(w.checkout, default="main", base=built[0].base,
                       landings=landings_of(built), method="merge")  # fmt: skip
    assert result.outcome == "held"


def test_a_push_that_landed_before_the_connection_died_is_a_landing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w, built = _two(tmp_path)
    _drop_the_connection(monkeypatch, after_landing=True)
    recorded: list = []  # type: ignore[type-arg]
    result = land_push(w.checkout, default="main", base=built[0].base,
                       landings=landings_of(built), method="merge",
                       record=recorded.append)  # fmt: skip
    assert result.outcome == "landed" and w.main() == built[0].sha and len(recorded) == 1


def test_a_failed_connection_that_landed_nothing_is_transient_not_a_halt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w, built = _two(tmp_path)
    main = w.main()
    _drop_the_connection(monkeypatch, after_landing=False)
    with pytest.raises(TransientPushError):
        w.checkout.push_leased([(built[0].sha, "refs/heads/main")],
                               {"refs/heads/main": built[0].base}, atomic=True)  # fmt: skip
    result = land_push(w.checkout, default="main", base=built[0].base,
                       landings=landings_of(built), method="merge")  # fmt: skip
    assert result.outcome == "transient" and "hung up" in result.detail and w.main() == main


# ------------------------------------------------------------------ git's words only (#2233)


@pytest.mark.parametrize("branch", ["fix/x", "fix/unauthorized-retry"])
def test_a_dead_connection_is_transient_whatever_the_branch_is_called(
    tmp_path: Path, branch: str
) -> None:
    """The real push over a port nobody listens on: its error message echoes the command, and
    so the branch's name, which is no word of git's."""
    w = world(tmp_path)
    w.fetch()
    git(w.clone, "remote", "set-url", "origin", "http://127.0.0.1:1/x.git")
    ref, sha = f"refs/heads/{branch}", w.main()
    with pytest.raises(TransientPushError) as leased:
        w.checkout.push_leased([(sha, ref)], {ref: None}, atomic=True)
    assert branch in str(leased.value)  # the operator still reads which push it was
    with pytest.raises(TransientPushError):
        gitseam.push_ref_cas(w.clone, "origin", sha, ref, expected_old=None)


def test_the_words_a_push_error_keeps_apart_hold_no_credentials(tmp_path: Path) -> None:
    """d-r18: the remote's own line names a URL with a token in it, so git's words do."""
    w = world(tmp_path)
    w.fetch()
    hook = w.origin / "hooks" / "pre-receive"
    hook.write_text('#!/bin/sh\necho "see https://s3cret@h.example/x.git" >&2\nexit 1\n')
    hook.chmod(0o755)
    ref = "refs/heads/fix/x"
    with pytest.raises(PushRefusedError) as refused:
        w.checkout.push_leased([(w.main(), ref)], {ref: None}, atomic=True)
    assert "@h.example/x.git" in refused.value.output
    assert "s3cret" not in refused.value.output and "s3cret" not in str(refused.value)


def test_a_push_past_its_timeout_is_transient_whatever_the_branch_is_called(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = world(tmp_path)
    w.fetch()
    monkeypatch.setattr(gitseam, "GIT_TIMEOUT_SECONDS", 0.0001)
    ref = "refs/heads/fix/unauthorized-retry"
    with pytest.raises(TransientPushError, match="timed out"):
        w.checkout.push_leased([("a" * 40, ref)], {ref: None}, atomic=True)


_HUNG_UP = "fatal: the remote end hung up unexpectedly"


@pytest.mark.parametrize(
    "named",
    [
        " ! [remote failure]  0123abc -> fix/unauthorized-retry (remote failed to report status)",
        "remote: Create a pull request for 'fix/unauthorized-retry' on GitHub by visiting:",
        "remote:      https://github.com/o/r/pull/new/fix/unauthorized-retry",
        "error: failed to push some refs to 'https://github.com/o/unauthorized.git'",
        "remote: To create a merge request for fix/unauthorized-retry, visit:",
        "remote: To create a merge request for unauthorized, visit:",
        "To github.com:o/unauthorized-app.git",
        "To git@h.example:unauthorized.git",
        "ssh: Could not resolve hostname unauthorized.example: Name or service not known",
        " ! [remote failure]  0123abc -> unauthorized (remote failed to report status)",
        "fatal: unable to access 'https://unauthorized.example:8443/r.git/': Failed to connect",
    ],
)
def test_a_name_git_prints_is_not_a_denial(named: str) -> None:
    assert gitseam.is_transport_failure(f"{named}\n{_HUNG_UP}")


@pytest.mark.parametrize(
    "denial",
    [
        "fatal: Authentication failed for 'https://github.com/o/r.git/'",
        "fatal: unable to access 'https://h.example/r.git/': The requested URL returned error: 403",
        "remote: You don't have write access; 401 Unauthorized, can't push",
        "remote: Unauthorized.",
        "remote: unauthorized_client",
        'remote: {"message": "Unauthorized"}',
        "remote: error:Unauthorized: token expired",
        " ! [remote rejected] 0123abc -> fix/x (pre-receive hook declined)",
        "ERROR: Permission to o/r.git denied to someone.",
    ],
)
def test_a_denial_beside_a_hang_up_is_still_a_denial(denial: str) -> None:
    assert not gitseam.is_transport_failure(f"{denial}\n{_HUNG_UP}")


def test_a_branch_named_like_a_protection_code_is_not_a_protection_refusal(tmp_path: Path) -> None:
    """d-r2: the refusal a push raises keeps git's words apart too, so the held reason gives
    the branch-protection advice only when the remote named the rule."""
    from fr.triage.queue_exec import refusal_reason

    w = world(tmp_path)
    w.fetch()
    hook = w.origin / "hooks" / "pre-receive"
    hook.write_text('#!/bin/sh\necho "denied by policy" >&2\nexit 1\n')
    hook.chmod(0o755)
    ref = "refs/heads/fix/GH006"
    with pytest.raises(PushRefusedError) as refused:
        w.checkout.push_leased([(w.main(), ref)], {ref: None}, atomic=True)
    assert "GH006" in str(refused.value)
    assert refusal_reason(refused.value).startswith("the remote refused")
    ruled = PushRefusedError("x", output="remote: error: GH006: Protected branch update failed")
    assert refusal_reason(ruled).startswith("the default branch refused")


# ------------------------------------------------------------------ the lease on main (l-tests-r2)


def test_main_moving_after_the_base_was_read_fails_the_lease_and_the_next_pass_rebuilds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A release commit lands on `main` between the pass reading its base and the landing
    push: the push fails with `lease`, nothing lands, and the next pass rebuilds on the new
    `main` and lands."""
    from fr.triage.model import QueueHaltEvent, QueueLandEvent

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.one_pass()  # build both
    real = gitseam.Checkout.push_leased
    moved: list[str] = []

    def push(self: gitseam.Checkout, refspecs, leases, *, atomic: bool):  # type: ignore[no-untyped-def]
        if atomic and not moved:  # the landing push: a release commit gets there first
            moved.append(d.w.move_main({"release.txt": "release: v1.0.1\n"}))
        return real(self, refspecs, leases, atomic=atomic)

    monkeypatch.setattr(gitseam.Checkout, "push_leased", push)
    lines = d.one_pass()
    assert any("a lease failed" in line for line in lines)
    assert d.events(QueueLandEvent) == [] and d.w.main() == moved[0]
    assert not d.events(QueueHaltEvent)
    for _ in range(5):
        d.one_pass()
    lands = d.events(QueueLandEvent)
    assert len(lands) == 1 and [e.batch for e in lands[0].entries] == ["b1", "b2"]
    parent = d.w.remote("refs/heads/main")
    assert moved[0] in git(d.w.origin, "rev-list", parent).split()


# ------------------------------------------------------------------ no hold (gates-and-queue R28)


def test_a_queue_that_builds_and_lands_pushes_no_hold_ref(tmp_path: Path) -> None:
    """R28: the queue keeps no `fr-hold/queue` ref; a landing pushes the slots and main only."""
    from fr.triage.model import QueueLandEvent

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    for _ in range(3):
        d.one_pass()
    assert d.events(QueueLandEvent)
    refs = git(d.w.origin, "for-each-ref", "--format=%(refname)").split()
    assert not [r for r in refs if "fr-hold" in r], refs


# ------------------------------------------------------------------ reads and resume


def test_a_failing_ls_remote_does_not_lose_the_halt_or_the_slot_lost_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r3: `_halt` and `_slot_lost` record their event though `main_now()` or the
    slot's read fails."""
    from fr.triage.model import QueueHaltEvent, QueueSlotLostEvent

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.one_pass()  # the queue's record (R28: started by its first event)
    real = gitseam.git

    def no_ls_remote(args: list[str], cwd: Path) -> str:
        if args[:1] == ["ls-remote"]:
            raise GitError("`git ls-remote` timed out")
        return real(args, cwd)

    monkeypatch.setattr(gitseam, "git", no_ls_remote)
    d.executor._halt("held", "refused")
    line = d.executor._slot_lost(1, "a" * 40, "since the queue last pushed it")
    (halt,) = d.events(QueueHaltEvent)
    (lost,) = d.events(QueueSlotLostEvent)
    assert halt.main is None and halt.detail == "refused"
    assert lost.found is None and "slot 1 was moved" in line


def _unreadable(repo: str, number: int) -> dict:  # type: ignore[type-arg]
    from fr.gh import GhError

    raise GhError("HTTP 502")


def test_an_unreadable_pr_is_a_read_failure_not_an_unmerged_one(tmp_path: Path) -> None:
    """l-errors-r7: no "autodetect manual merge" advice for a PR that could not be read."""
    from fr.triage.queue_exec import read_back, read_back_split

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.f.pr_view = _unreadable  # type: ignore[method-assign]
    assert read_back_split(d.f, "r", [1, 2]) == ((), {1: "HTTP 502", 2: "HTTP 502"})
    assert read_back(d.f, "r", [1, 2]) == (1, 2)  # unknown is not merged, as before


def test_the_gate_names_an_unreadable_landing_instead_of_advising_autodetect(
    tmp_path: Path,
) -> None:
    from fr.triage.model import QueueLandEvent
    from fr.triage.wave_queue import plan_queue

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    for _ in range(3):
        d.one_pass()
    assert d.events(QueueLandEvent)
    plan = plan_queue(d.snapshot())
    d.f.pr_view = _unreadable  # type: ignore[method-assign]
    gated = d.executor.gate(plan, d.records[-1], d.batches.values())
    texts = [a.detail for a in gated.actions if a.kind == "queue-need"]
    assert not any("autodetect" in t for t in texts)
    assert gated is plan or any("cannot read whether" in t for t in texts)


def test_a_landed_operator_entry_that_cannot_be_read_is_not_taken_as_merged(
    tmp_path: Path,
) -> None:
    """Its number is on record, so a failed read of its PR is no missing PR."""
    from fr.triage.model import QueueEntryRef, QueueLandEvent, QueueMergedEvent
    from fr.triage.wave_queue import plan_queue

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    for _ in range(3):
        d.one_pass()
    record = d.records[-1]
    land = d.events(QueueLandEvent)[-1]
    operator = QueueEntryRef(pr=7, kind="operator")
    events = [e.model_copy(update={"entries": [operator]}) if e == land else e
              for e in record.events if not isinstance(e, QueueMergedEvent)]  # fmt: skip
    plan = plan_queue(d.snapshot())
    d.f.pr_view = _unreadable  # type: ignore[method-assign]
    d.executor.ports = replace(d.executor.ports, pr_of=lambda key: None)
    before = len(d.events(QueueMergedEvent))
    gated = d.executor.gate(plan, record.model_copy(update={"events": events}), d.batches.values())
    assert any("cannot read whether" in a.detail and "#7" in a.detail for a in gated.actions)
    assert len(d.events(QueueMergedEvent)) == before


def test_resume_does_not_take_an_unread_operator_entry_as_unmerged(tmp_path: Path) -> None:
    """`land: merge`: its number is on record; taken as unmerged, a shorter landing would be
    recorded and the queue halted over a tree that is right."""
    from types import SimpleNamespace

    from fr.triage.model import QueueBuiltEvent, QueueEntryRef, QueueLandEvent

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.one_pass()
    record, built = d.records[-1], d.events(QueueBuiltEvent)[0]
    entry = built.model_copy(update={"entry": QueueEntryRef(pr=7, kind="operator")})
    record = record.model_copy(update={"events": [*record.events, entry]})
    d.f.pr_view = _unreadable  # type: ignore[method-assign]
    d.executor.ports = replace(d.executor.ports, pr_of=lambda key: None)
    (line,) = d.executor._resume_merged(record, [SimpleNamespace(chain=("operator#7",))])
    assert "could not read whether operator#7 merged" in line and "HTTP 502" in line
    assert d.events(QueueLandEvent) == []


def test_resume_reads_a_failed_merge_check_as_unknown_and_records_nothing(
    tmp_path: Path,
) -> None:
    """l-errors-r8: `land: merge`, a driver killed after its first merge, and the forge
    unreadable on resume: no shorter landing is recorded."""
    from fr.triage.model import QueueLandEvent
    from fr.triage.wave_queue import QueueConfig

    from tests.integration.test_queue_resume import KilledError, _driver, _kill_after_merge

    d = _driver(tmp_path, QueueConfig(ci="none", land="merge"))
    d.one_pass()  # build both (R28: no open pass)
    _kill_after_merge(d, 1)
    with pytest.raises(KilledError):
        d.one_pass()
    real = d.f.pr_view
    d.f.pr_view = _unreadable  # type: ignore[method-assign]
    lines = d.executor.resume(d.records[-1], d.records)
    assert any("could not read whether b1 merged" in line for line in lines)
    assert d.events(QueueLandEvent) == []
    d.f.pr_view = real  # type: ignore[method-assign]
    assert any("had merged through the forge" in line for line in d.executor.resume(d.records[-1]))


def test_a_recorded_combination_this_clone_never_had_is_built_again(tmp_path: Path) -> None:
    """l-errors-r9: another host's record names a combination in no object store reachable
    from this clone: the slot is fetched, and when still missing it is rebuilt (a slot-lost
    record), never given a check read."""
    from fr.triage.model import QueueBuiltEvent, QueueSlotLostEvent

    from tests.integration.test_queue_resume import KilledError, _driver

    d = _driver(tmp_path)
    d.kill_on = lambda e: isinstance(e, QueueBuiltEvent)
    with pytest.raises(KilledError):
        d.one_pass()  # slot 1 recorded, never pushed
    d.kill_on = lambda e: False
    fresh = tmp_path / "fresh-clone"
    git(tmp_path, "clone", "--quiet", str(d.w.origin), str(fresh))
    d.w.clone = fresh
    d.executor.ports = d.ports()  # the driver now works from the other host's clone
    lines = d.executor.resume(d.records[-1], d.records)
    assert any("not in this clone or on the remote" in line for line in lines)
    assert len(d.events(QueueSlotLostEvent)) == 1
