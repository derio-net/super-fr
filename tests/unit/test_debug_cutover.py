"""A scope's first collect, not each repo's first successful read."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.triage import debug_cutover as cutover
from fr.triage import lease, state_ref
from fr.triage.errors import TriageError
from fr.triage.scope_config import ScopeDurable, write_durable

from tests.unit.test_triage_state_ref import PRIVATE, SCOPE_ID, _clone, _state, origin

__all__ = ["origin"]


def test_first_collect_is_final_even_when_one_repo_was_missing(
    tmp_path: Path, origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state(_clone(tmp_path, "one", origin))
    write_durable(state, ScopeDurable(state_repo="o/r"))
    pin = "a" * 40

    def read(repo: str) -> str | None:
        if repo == "o/unreadable":
            raise TriageError("unreadable")
        return pin if repo == "o/r" else None

    said = cutover.remember(state, SCOPE_ID, ["o/r", "o/missing", "o/unreadable"], read)
    # l-errors-r5: the unreadable repo gets no credit, and the collect says so
    assert said is not None and "o/unreadable (unreadable)" in said, said
    assert "never gets legacy debug credit" in said and "o/missing" not in said

    def push() -> str:
        return state_ref.push_state(
            state, str(origin), SCOPE_ID, expected_old=state_ref.read_base(state), **PRIVATE
        )

    def lost() -> None:
        raise TriageError("lost lease")

    def check() -> None:
        assert lease.load_lease(state) is not None

    lease.acquire(state, "host:a", datetime.now(UTC), scope_id=SCOPE_ID, push=push)
    for guard, commit in ((lost, push), (check, lost), (check, lambda: None)):
        with pytest.raises(TriageError):
            cutover.publish(state, SCOPE_ID, guard, commit)
        assert not (state / cutover.FILE).exists()
        assert cutover.confirmed(state, SCOPE_ID, "o/r") is None
    cutover.remember(state, SCOPE_ID, ["o/r", "o/added"], lambda repo: "b" * 40)
    cutover.publish(state, SCOPE_ID, check, push)
    restart = _state(_clone(tmp_path, "restart", origin))
    state_ref.fetch_state(restart, str(origin), SCOPE_ID)
    assert cutover.confirmed(restart, SCOPE_ID, "o/r") == pin
    for other in ("o/missing", "o/unreadable", "o/added"):
        assert cutover.confirmed(restart, SCOPE_ID, other) is None

    def broken(*_a: object) -> bytes:
        raise OSError("io")

    with monkeypatch.context() as m:  # a read that fails is unknown, with its cause
        m.setattr(cutover.gitseam, "show_bytes", broken)
        with pytest.raises(TriageError, match="debug cutover .* cannot be read: io"):
            cutover.confirmed(restart, SCOPE_ID, "o/r")
    (state / cutover.FILE).unlink()
    push()
    assert cutover.confirmed(restart, SCOPE_ID, "o/r") is None
    state_ref.fetch_state(restart, str(origin), SCOPE_ID)
    cutover.remember(restart, SCOPE_ID, ["o/r"], lambda repo: "c" * 40)
    assert cutover.confirmed(restart, SCOPE_ID, "o/r") is None
    assert not (restart / cutover.PENDING).exists()


def test_even_a_live_local_lease_cannot_publish_past_a_remote_move(tmp_path, origin):
    first = _state(_clone(tmp_path, "driver", origin))
    write_durable(first, ScopeDurable(state_repo="o/r"))

    def push(target=first):
        return state_ref.push_state(
            target, str(origin), SCOPE_ID, expected_old=state_ref.read_base(target), **PRIVATE
        )

    lease.acquire(first, "host:a", datetime.now(UTC), scope_id=SCOPE_ID, push=push)
    cutover.remember(first, SCOPE_ID, ["o/r"], lambda repo: "a" * 40)
    second = _state(_clone(tmp_path, "other", origin))
    state_ref.fetch_state(second, str(origin), SCOPE_ID)

    def raced():
        assert lease.load_lease(first)
        (second / "judgements.yaml").write_text("schema: 17\n")
        push(second)

    with pytest.raises(state_ref.StateRefConflict):
        cutover.publish(first, SCOPE_ID, raced, push)
    assert not (first / cutover.FILE).exists()
    assert cutover.confirmed(first, SCOPE_ID, "o/r") is None
    state_ref.fetch_state(first, str(origin), SCOPE_ID)
    cutover.remember(first, SCOPE_ID, ["o/r"], lambda repo: "b" * 40)
    cutover.publish(first, SCOPE_ID, lambda: lease.load_lease(first), push)
    assert cutover.confirmed(first, SCOPE_ID, "o/r") == "a" * 40


@pytest.mark.parametrize(
    "word",
    [
        "After merge",
        "Post-merge steps",
        "Rollout",
        "After merging",
        "After the merge",
        "Once merged",
    ],
)
def test_handwritten_steps_never_replace_a_declaration(word: str) -> None:
    from fr.ops.prose import SPEC_STEP_WORDS, names_step
    from fr.record.pr_body import handwritten_after_merge

    assert names_step(word, SPEC_STEP_WORDS)
    for minimal in (False, True):
        for heading in (f"## {word}", f"**{word}:** migrate"):
            assert handwritten_after_merge(heading, minimal=minimal)
            assert not handwritten_after_merge(f"```\n{heading}\n```", minimal=minimal)
