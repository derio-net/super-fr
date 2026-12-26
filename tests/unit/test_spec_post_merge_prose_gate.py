"""The spec's post-merge prose is refused (spec 2026-12-01-post-merge-steps R2, R3):
`brainstorm` and `spec-review` refuse, exit 2 and before anything is written, a spec with a
command in a section whose heading names a post-merge step; `deliver` refuses the same spec
before it renders the PR body."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.run.model import load_run_state
from fr.run.verdict import RunRefusal

from tests.unit.record_support import RUN, commit_all, fr, head, snapshot, write_record
from tests.unit.test_spec_design_shape_gate import (
    FENCED_SECTION,
    SPEC_REL,
    _at_brainstorm,
    _brainstorm_record,
    _flat,
    _resolve,
)

pytestmark = pytest.mark.own_artifacts

CMD = "fr triage state import --from docs/triage --only history"
ROLLOUT = FENCED_SECTION + f"\n## Rollout\n\nAfter merge, run `{CMD}`.\n"


def _assert_prose_refused(root: Path, record: Path, step: str) -> None:
    sha, files = head(root), snapshot(root)
    out = _resolve(root, record, step)
    assert out.exit_code == 2, out.output
    flat = _flat(out.output)
    for part in (SPEC_REL, "## Rollout", CMD, "ops.yaml", "fr ops"):
        assert part in flat, (part, out.output)
    assert (head(root), snapshot(root)) == (sha, files)


def test_brainstorm_refuses_a_spec_with_a_rollout_command(tmp_path: Path) -> None:
    root = _at_brainstorm(tmp_path, ROLLOUT)
    _assert_prose_refused(root, _brainstorm_record(root), "brainstorm")
    assert load_run_state(root, RUN).steps["brainstorm"].state != "done"


def test_brainstorm_accepts_a_rollout_with_prose_only(tmp_path: Path) -> None:
    root = _at_brainstorm(tmp_path, FENCED_SECTION + "\n## Rollout\n\nShips with the release.\n")
    out = _resolve(root, _brainstorm_record(root))
    assert out.exit_code == 0, out.output
    assert load_run_state(root, RUN).steps["brainstorm"].state == "done"


def test_spec_review_refuses_a_spec_that_gained_a_rollout_command(tmp_path: Path) -> None:
    from tests.unit.test_record_apply import _spec_review_record

    root = _at_brainstorm(tmp_path, FENCED_SECTION)
    accepted = _resolve(root, _brainstorm_record(root))
    assert accepted.exit_code == 0, accepted.output
    # Change the spec before issuing review; editing it afterwards trips the
    # stale-input guard first and never exercises the command check.
    (root / SPEC_REL).write_text((root / SPEC_REL).read_text() + f"\n## Rollout\n\n`{CMD}`\n")
    commit_all(root, "a rollout step")
    issued = fr(root, ["run", "advance", RUN])
    assert issued.exit_code == 0, issued.output
    record = write_record(root, _spec_review_record())
    commit_all(root, "spec-review record")
    _assert_prose_refused(root, record, "spec-review")
    assert load_run_state(root, RUN).steps["spec-review"].state == "running"


# -- deliver (R3) --------------------------------------------------------------------------

STATE: Any = SimpleNamespace(run="r1", branch="feat/x", pr=None, steps={})


def _spec_at(mp: pytest.MonkeyPatch, tmp_path: Path, text: str | None) -> None:
    import fr.artifacts.paths
    import fr.requirements

    spec = tmp_path / SPEC_REL
    if text is not None:
        spec.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text(text)
    mp.setattr(fr.requirements, "run_spec", lambda _s: None if text is None else SPEC_REL)
    mp.setattr(fr.artifacts.paths, "emitted_path", lambda root, rel: root / rel)


@pytest.mark.parametrize("heading", ["Rollout", "After merging", "After the merge", "Once merged"])
def test_deliver_prose_gate_refuses_the_same_spec(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, heading: str
) -> None:
    from fr.run.deliver import deliver_prose_gate

    _spec_at(monkeypatch, tmp_path, ROLLOUT.replace("## Rollout", f"## {heading}"))
    with pytest.raises(RunRefusal) as raised:
        deliver_prose_gate(tmp_path, STATE)
    assert raised.value.exit_code == 2
    text = _flat(" ".join(say.text for say in raised.value.lines))
    for part in (SPEC_REL, f"## {heading}", CMD, "ops.yaml", "fr ops"):
        assert part in text, part


@pytest.mark.parametrize("text", [FENCED_SECTION, None], ids=["clean", "no-spec"])
def test_deliver_prose_gate_passes_a_clean_spec_and_a_run_with_none(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str | None
) -> None:
    from fr.run.deliver import deliver_prose_gate

    _spec_at(monkeypatch, tmp_path, text)
    assert deliver_prose_gate(tmp_path, STATE) is None


def test_deliver_pr_gate_refuses_before_rendering(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import fr.run.deliver as deliver
    from fr.record import pr_body

    _spec_at(monkeypatch, tmp_path, ROLLOUT)

    def _no_render(*_a: object) -> str:
        raise AssertionError("rendered before the prose gate")

    monkeypatch.setattr(pr_body, "render_pr_body", _no_render)
    with pytest.raises(RunRefusal) as raised:
        deliver.deliver_pr_gate(tmp_path, STATE, None, lambda _say: None)
    assert raised.value.exit_code == 2
    assert CMD in " ".join(say.text for say in raised.value.lines)


# -- an unreadable spec (#1895) -------------------------------------------------------------

UNREADABLE = b"# spec\n\xff\xfe\n"


def _assert_unreadable_refused(root: Path, record: Path, step: str) -> None:
    sha, files = head(root), snapshot(root)
    out = _resolve(root, record, step)
    assert out.exit_code == 2, out.output
    flat = _flat(out.output)
    assert f"{SPEC_REL} cannot be read" in flat and "0xff" in flat, out.output
    assert "Design shape" not in flat
    assert (head(root), snapshot(root)) == (sha, files)


def test_brainstorm_refuses_a_spec_that_is_not_utf8_naming_the_read_error(
    tmp_path: Path,
) -> None:
    root = _at_brainstorm(tmp_path, FENCED_SECTION)
    (root / SPEC_REL).write_bytes(UNREADABLE)
    commit_all(root, "an unreadable spec")
    _assert_unreadable_refused(root, _brainstorm_record(root), "brainstorm")


def test_spec_review_refuses_a_spec_that_became_unreadable(tmp_path: Path) -> None:
    from tests.unit.test_record_apply import _spec_review_record

    root = _at_brainstorm(tmp_path, FENCED_SECTION)
    accepted = _resolve(root, _brainstorm_record(root))
    assert accepted.exit_code == 0, accepted.output
    (root / SPEC_REL).write_bytes(UNREADABLE)
    commit_all(root, "an unreadable spec")
    issued = fr(root, ["run", "advance", RUN])
    assert issued.exit_code == 0, issued.output
    record = write_record(root, _spec_review_record())
    commit_all(root, "spec-review record")
    _assert_unreadable_refused(root, record, "spec-review")


def test_deliver_prose_gate_refuses_an_unreadable_spec_naming_the_read_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.run.deliver import deliver_prose_gate

    _spec_at(monkeypatch, tmp_path, "placeholder")
    (tmp_path / SPEC_REL).write_bytes(UNREADABLE)
    with pytest.raises(RunRefusal) as raised:
        deliver_prose_gate(tmp_path, STATE)
    assert raised.value.exit_code == 2
    text = _flat(" ".join(say.text for say in raised.value.lines))
    assert f"{SPEC_REL} cannot be read" in text and "0xff" in text


def test_deliver_prose_gate_passes_a_run_whose_spec_file_is_not_there(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.run.deliver import deliver_prose_gate

    _spec_at(monkeypatch, tmp_path, "placeholder")
    (tmp_path / SPEC_REL).unlink()
    assert deliver_prose_gate(tmp_path, STATE) is None
