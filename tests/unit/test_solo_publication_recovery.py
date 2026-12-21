"""Recovering a pending boundary refuses whatever it cannot prove (l-tests-r4): another
destination, another run's boundary, several pending, a remote receipt that disagrees, a
destination that vanished, quiet state without its code, a cursor that is not the committed
one; and a placement move waits while a boundary is pending."""

from dataclasses import replace

import pytest
from fr.artifacts.paths import artifact_root
from fr.git_policy.push import PushRefusedError
from fr.run import publication
from fr.run.model import load_run_state

from tests.unit.settings_repo import feature_id_of, git
from tests.unit.test_solo_publication import advance, reject, workspace


def _pending(tmp_path, placement="repo"):
    """A run whose first boundary is committed and was refused by origin: pending."""
    wt, run = workspace(tmp_path, placement)
    hook = reject(tmp_path / "origin.git")
    assert advance(run).exit_code == 2
    state = load_run_state(wt, "book" if placement == "repo" else feature_id_of("book"))
    dest = publication.destination(wt, state)
    ((commit, receipt),) = dest.outstanding()
    return wt, run, hook, state, dest, commit, receipt


def test_a_changed_push_destination_refuses_the_pending_boundary(tmp_path):
    wt, run, hook, *_ = _pending(tmp_path)
    hook.unlink()
    other = tmp_path / "other.git"
    git(tmp_path, "init", "-q", "--bare", str(other))
    git(wt, "remote", "set-url", "origin", str(other))  # the remote now names another repo
    result = advance(run)
    assert result.exit_code == 2 and "publication destination changed" in result.output, (
        result.output
    )
    assert not git(other, "for-each-ref")  # nothing reached the new destination
    assert not (wt.parent / "second").exists()


def test_another_runs_boundary_and_a_changed_cursor_are_refused(tmp_path):
    wt, _, hook, state, dest, commit, receipt = _pending(tmp_path)
    hook.unlink()
    with pytest.raises(PushRefusedError, match="another run owns this pending boundary"):
        publication._publish(wt, state.model_copy(update={"run": "other"}), dest, commit, receipt)
    with pytest.raises(PushRefusedError, match="cursor differs from committed boundary"):
        publication._publish(wt, state.model_copy(update={"paused": True}), dest, commit, receipt)
    assert not git(wt, "ls-remote", "--heads", "origin", "feat/book")


def test_several_pending_boundaries_are_never_guessed_between(tmp_path, monkeypatch):
    wt, _, hook, state, dest, commit, receipt = _pending(tmp_path)
    hook.unlink()
    second = replace(receipt, key="k" * len(receipt.key))
    monkeypatch.setattr(
        publication.Destination, "outstanding", lambda self: [(commit, receipt), (commit, second)]
    )
    with pytest.raises(publication.PublicationPendingError, match="multiple unpublished") as e:
        publication.reconcile(wt, state)
    # l-errors-r12: each boundary and its owner named; no blind retry advised, since none helps
    why = str(e.value)
    assert f"{receipt.key} (owner this run)" in why and f"{second.key} (owner this run)" in why
    assert "Once that is dealt with" in why and "retry" not in why
    assert not git(wt, "ls-remote", "--heads", "origin", "feat/book")


def test_a_push_that_leaves_no_receipt_names_the_boundary_and_its_destination(
    tmp_path, monkeypatch
):
    """l-errors-r12: the refusal names the boundary and the branch to inspect."""
    wt, run, hook, state, dest, commit, receipt = _pending(tmp_path)
    hook.unlink()
    monkeypatch.setattr(publication, "_confirmed", lambda *args: False)
    result = advance(run)
    said = " ".join(result.output.split())
    assert result.exit_code == 2, said
    assert f"no published receipt for boundary {receipt.key} on origin {dest.branch}" in said
    assert "retry" not in said


def test_a_remote_receipt_that_disagrees_and_a_vanished_destination_refuse(tmp_path):
    wt, run, hook, state, dest, commit, receipt = _pending(tmp_path)
    hook.unlink()
    assert advance(run).exit_code == 0  # published
    tip = publication._fetch(dest)
    assert publication._confirmed(wt, state, dest, receipt, tip, commit)
    forged = replace(receipt, payload="0" * len(receipt.payload))
    with pytest.raises(PushRefusedError, match="conflicting receipt"):
        publication._confirmed(wt, state, dest, forged, tip, commit)
    git(tmp_path / "origin.git", "update-ref", "-d", "refs/heads/feat/book")
    with pytest.raises(PushRefusedError, match="published destination disappeared"):
        publication._fetch(dest)


def test_quiet_state_without_its_code_reachable_is_not_published(tmp_path):
    wt, run, hook, state, _, _, _ = _pending(tmp_path, "quiet")
    hook.unlink()
    assert advance(run).exit_code == 0  # state and code published together
    dest = publication.destination(wt, state)
    tip = publication._fetch(dest)
    (commit, receipt), *_ = publication.boundaries.history(dest.space.checkout, tip)
    git(wt, "commit", "--allow-empty", "-qm", "fix(book): not pushed")
    with pytest.raises(PushRefusedError, match="does not have matching reachable code"):
        publication._confirmed(wt, state, dest, receipt, tip, commit)
    assert git(tmp_path / "origin.git", "rev-parse", "fr") == git(
        artifact_root(wt), "rev-parse", "HEAD"
    )


def test_a_placement_move_waits_for_a_pending_boundary(tmp_path):
    """l-tests-r4's defect: a move would carry a pending boundary to a destination its run
    never published to; it refuses naming the boundary until the run published it."""
    from fr.placement.move import MoveError, move, pending_boundaries

    wt, run, hook, _, _, _, receipt = _pending(tmp_path)
    assert any(receipt.key in line for line in pending_boundaries(wt))
    with pytest.raises(MoveError, match="boundary waits to publish") as refused:
        move(wt, "quiet", emit=lambda _: None, forge=lambda slug: [], queue=lambda r: [])
    assert receipt.key in str(refused.value)
    hook.unlink()
    assert advance(run).exit_code == 0
    assert pending_boundaries(wt) == []
