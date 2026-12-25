"""The devops gate is two gates (spec 2026-12-09-gates-and-queue R29a).

`ops-pre` holds the merge and comes from the plan's pre-merge ops alone; `ops-post` is a
post-merge gate, per environment, from its post-merge ops. A plan with only a post-merge
op is therefore not held before its merge.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.labels import pre_merge_held
from fr.ops.load import plan_op_promotion
from fr.verification.labels import desired_labels

from tests.fixture_loader import copy_fixture_tree

FIXTURES = Path(__file__).parent / "fixtures" / "ops"
PLAN = Path(f"{ARTIFACT_ROOT}/plans/p")

POST_ONLY = """\
schema_version: 1
ops:
  - id: rotate
    summary: Rotate the token
    phase: post-merge
  - id: deploy-prod
    summary: Deploy to prod
    phase: post-merge
    env: prod
"""


def _repo(tmp_path: Path, ops_yaml: str | None = None) -> Path:
    root = tmp_path / "repo"
    copy_fixture_tree(FIXTURES / "yaml-only", root)
    if ops_yaml is not None:
        (root / PLAN / "ops.yaml").write_text(ops_yaml)
    return root


def _held_before_merge(instances: frozenset[str]) -> frozenset[str]:
    names = [d.name for d in desired_labels(frozenset({"none"}), instances)]
    return pre_merge_held(names)


def test_a_plan_with_only_a_post_merge_op_carries_ops_post_and_no_ops_pre(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path, POST_ONLY)
    instances, unknown = plan_op_promotion(root, root / PLAN)
    assert (instances, unknown) == (frozenset({"ops-post", "ops-post@prod"}), False)
    assert _held_before_merge(instances) == frozenset()


def test_a_plan_with_a_pre_merge_op_carries_ops_pre(tmp_path: Path) -> None:
    root = _repo(tmp_path)  # create-key is pre-merge, rotate post-merge
    instances, unknown = plan_op_promotion(root, root / PLAN)
    assert (instances, unknown) == (frozenset({"ops-pre", "ops-post"}), False)
    assert _held_before_merge(instances) == frozenset({"ops-pre"})
    names = {d.name for d in desired_labels(frozenset({"none"}), instances)}
    assert {"gate:ops-pre", "gate:ops-post"} <= names


def test_a_plan_with_only_a_pre_merge_op_carries_no_ops_post(tmp_path: Path) -> None:
    pre_only = POST_ONLY.replace("post-merge\n  - id", "pre-merge\n  - id").split(
        "  - id: deploy-prod"
    )[0]
    root = _repo(tmp_path, pre_only)
    assert plan_op_promotion(root, root / PLAN) == (frozenset({"ops-pre"}), False)


def test_a_plan_whose_ops_cannot_be_read_carries_both(tmp_path: Path) -> None:
    root = _repo(tmp_path, "ops: [not, a, mapping\n")
    instances, unknown = plan_op_promotion(root, root / PLAN)
    assert (instances, unknown) == (frozenset({"ops-pre", "ops-post"}), True)
    assert _held_before_merge(instances) == frozenset({"ops-pre"})


# --- the environment limit (R29a) ----------------------------------------------------

ENV_29 = "e" + "x" * 28
ENV_30 = "e" + "x" * 29
ENV_31 = "e" + "x" * 30


def test_the_environment_limit_is_29_so_the_longest_label_fits_50() -> None:
    from fr.gates import env_fits, is_env

    assert len(f"gate:ops-post@{ENV_29}-passed") == 50
    assert env_fits(ENV_29) and not env_fits(ENV_30)
    # read: what fr wrote before R29a (p1-r5)
    assert is_env(ENV_31) and not is_env(ENV_31 + "a")


def test_a_31_character_environment_still_reads_on_a_spec_line_and_an_op() -> None:
    """p1-r5: fr before R29a wrote up to 31 characters, so a frozen, merged spec or ops.yaml
    with one still reads; 32 never did."""
    import pytest
    from fr.ops.model import Op
    from fr.verification.spec_section import SectionError, parse_section
    from pydantic import ValidationError

    text = "# S\n\n## Verification\n\nstrategy: candidate\nenvironments: {}\n"
    section = parse_section(text.format(ENV_31))
    assert section is not None and section.envs == (ENV_31,)
    with pytest.raises(SectionError):
        parse_section(text.format(ENV_31 + "a"))
    base = {"id": "o", "summary": "s", "phase": "post-merge"}
    assert Op.model_validate({**base, "env": ENV_31}).env == ENV_31
    with pytest.raises(ValidationError):
        Op.model_validate({**base, "env": ENV_31 + "a"})


def test_a_30_character_environment_is_refused_where_it_is_written(tmp_path: Path) -> None:
    """R29a: the plan's self-review, the check of a live spec and its ops, refuses an
    environment of 30 characters on the spec's `environments:` line and on an op, naming
    the limit and why; 29 passes."""
    from tests.unit.test_plan_review_instances import _errors

    ops = (
        "schema_version: 1\nops:\n  - id: deploy\n    summary: deploy it\n"
        "    phase: post-merge\n    check: 'true'\n    env: {}\n"
    )
    verification = "strategy: none\nenvironments: {}\n"
    errors = _errors(tmp_path / "a", verification=verification.format(ENV_30),
                     ops=ops.format(ENV_30))  # fmt: skip
    long = [e for e in errors if "29 characters" in e and "50" in e]
    assert len(long) == 2, errors
    errors = _errors(tmp_path / "b", verification=verification.format(ENV_29),
                     ops=ops.format(ENV_29))  # fmt: skip
    assert not [e for e in errors if "29 characters" in e], errors


def test_a_30_character_environment_is_refused_by_gate_pass(
    tmp_path: Path, monkeypatch: object
) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    _fake_forge(monkeypatch, tmp_path, ["gate:tester"])  # no old hold of that environment

    res = CliRunner().invoke(
        app,
        [
            "gate",
            "pass",
            "--repo",
            "o/r",
            "--pr",
            "5",
            "--notes",
            "n",
            "--gate",
            f"tester@{ENV_30}",
        ],
    )
    assert res.exit_code == 2, res.output
    assert "29 characters" in res.output and "50" in res.output


def test_an_old_long_environment_label_reads_and_passes_in_its_own_spelling() -> None:
    """p1-r5: `gate:devops@<30 or 31>` is the `ops-post` instance and its old `-passed`
    passes it; `gate:ops-post@<31>-passed` would not fit 50, so a pass of that hold writes
    the old spelling, the one label that fits, and removes the old hold."""
    from fr.labels import gate_held, held_gates, malformed_gate_labels, passed_gates
    from fr.verification.labels import pass_gate

    old = "dev" + "ops"
    hold = f"gate:{old}@{ENV_31}"
    assert held_gates([hold]) == {f"ops-post@{ENV_31}"} and not malformed_gate_labels([hold])
    assert passed_gates([f"{hold}-passed"]) == {f"ops-post@{ENV_31}"}
    assert not gate_held([hold, f"{hold}-passed"])

    class Forge:
        def __init__(self) -> None:
            self.edits: list[tuple[frozenset[str], frozenset[str]]] = []

        def ensure_labels(self, repo: str, labels: object) -> None:
            pass

        def edit_pr_labels(self, repo: str, pr: int, *, add: frozenset[str],
                           remove: frozenset[str]) -> None:  # fmt: skip
            self.edits.append((add, remove))

    forge = Forge()
    pass_gate(forge, "o/r", 5, f"ops-post@{ENV_31}", why="w", comment=False,  # type: ignore[arg-type]
              labels=[hold], envs=(ENV_31,))  # fmt: skip
    assert forge.edits == [(frozenset({f"{hold}-passed"}), frozenset({hold}))]
    assert len(f"{hold}-passed") <= 50


def test_a_new_label_of_a_30_character_environment_is_never_written() -> None:
    import pytest
    from fr.verification.labels import pass_gate

    with pytest.raises(ValueError, match="29 characters"):
        pass_gate(object(), "o/r", 5, f"ops-post@{ENV_30}", why="w", comment=False,  # type: ignore[arg-type]
                  labels=[f"gate:ops-post@{ENV_30}"], envs=(ENV_30,))  # fmt: skip


# -- p1-r4: an old `gate:devops` on an open PR holds the merge only by the plan's verdict -----

_OLD_HOLD = "gate:dev" + "ops"


def test_the_board_holds_an_old_label_only_while_the_plan_has_a_pre_merge_op() -> None:
    """R29a, R29b: the run cursor at the PR head carries its plan's verdict (`pre_ops`); a
    readable plan with no pre-merge op holds nothing before the merge, and a cursor that does
    not say (an older facts file, an unread plan) holds, fail closed."""
    from tests.unit.test_triage_board_lanes import _col, _cursor, _open

    cursor = _cursor("none")
    held = _open({**cursor, "pre_ops": True}, labels=["approved-fr", _OLD_HOLD])
    assert _col(*held) == "needs-" + "dev" + "ops"
    silent = {k: v for k, v in cursor.items() if k != "pre_ops"}  # a cursor that does not say
    unknown = _open(silent, labels=["approved-fr", _OLD_HOLD])
    assert _col(*unknown) == "needs-" + "dev" + "ops"
    free = _open({**cursor, "pre_ops": False}, labels=["approved-fr", _OLD_HOLD])
    assert _col(*free) != "needs-" + "dev" + "ops"
    # a new `gate:ops-pre` holds whatever the cursor says
    pre = _open({**cursor, "pre_ops": False}, labels=["approved-fr", "gate:ops-pre"])
    assert _col(*pre) == "needs-" + "dev" + "ops"


def test_readiness_reads_the_old_label_by_the_cursor_at_the_live_head() -> None:
    from fr.triage.model import CursorPosition
    from fr.triage.readiness import gated

    from tests.unit.test_wave_queue_planner import _batch, _live, _qs

    d = _batch("d", 2)
    live = {"d": _live(101, "head-d", labels=(_OLD_HOLD,))}

    def qs(pre_ops: bool, head: str = "head-d", read: str = "read", **kw: object) -> object:
        position = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=pre_ops)
        cursors = {"d": (head, position, read)}
        return _qs([d], {"d": "pr-open"}, live=live, numbers={"d": 101}, cursors=cursors, **kw)

    assert gated(d.id, live["d"], qs(True))  # type: ignore[arg-type]
    assert not gated(d.id, live["d"], qs(False))  # type: ignore[arg-type]
    assert gated(d.id, live["d"], qs(False, head="older"))  # type: ignore[arg-type]
    assert gated(d.id, live["d"], qs(False, read="unread"))  # type: ignore[arg-type]
    assert not gated(d.id, live["d"], qs(True, released=frozenset({"d"})))  # type: ignore[arg-type]


class _PlanView:
    """A view holding plan folders by slug; records each read's commit."""

    placement = "quiet"

    def __init__(self, plans: dict[str, dict[str, str]], runs: dict[str, str] | None = None):
        self.plans, self.runs, self.commits = plans, runs or {}, []

    def tip(self) -> str:
        return "pinned-sha"

    def files(self, kind: str, *, branch: str, commit: object = None,
              below: str = "") -> dict[str, str]:  # fmt: skip
        self.commits.append(commit)
        if kind == "run":
            return self.runs
        assert below, "a plan read names its folder"
        return {f"{below}/{n}": t for n, t in self.plans.get(below, {}).items()}


_OP = "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: {}\n    check: 'true'\n"
_POST = {"ops.yaml": _OP.format("post-merge")}
_PRE = {"ops.yaml": _OP.format("pre-merge")}
_RUN = "2026-12-x--run-1"  # a clean-layout run of feature 2026-12-x


def _plan(slug: str) -> str:
    return f"{ARTIFACT_ROOT}/plans/{slug}"


def test_the_head_cursor_read_carries_the_plans_pre_merge_verdict() -> None:
    """`plan_pre_ops` reads every plan the run emitted: a pre-merge op, or a plan it cannot
    find, is True; plans whose ops are all post-merge are False."""
    from fr.triage.cursor import plan_pre_ops

    view = _PlanView({"2026-12-x--a": _POST, "2026-12-x--b": _PRE})
    own = [(_RUN, [_plan("2026-12-x--a")])]
    assert plan_pre_ops(view, "feat/x", "c", own) is False  # type: ignore[arg-type]
    assert plan_pre_ops(view, "feat/x", "c", [(_RUN, [_plan("2026-12-x--b")])]) is True  # type: ignore[arg-type]
    assert plan_pre_ops(view, "feat/x", "c", [(_RUN, [_plan("2026-12-x--gone")])]) is True  # type: ignore[arg-type]
    assert plan_pre_ops(view, "feat/x", "c", [(_RUN, [])]) is True  # type: ignore[arg-type]
    assert plan_pre_ops(view, "feat/x", "c", []) is True  # type: ignore[arg-type]
    broken = _PlanView({"2026-12-x--a": {"ops.yaml": "ops: [ {"}})
    assert plan_pre_ops(broken, "feat/x", "c", own) is True  # type: ignore[arg-type]


def test_every_emitted_plan_is_read_and_a_later_pre_merge_op_holds() -> None:
    from fr.triage.cursor import plan_pre_ops

    view = _PlanView({"2026-12-x--a": _POST, "2026-12-x--b": _PRE})
    both = [(_RUN, [_plan("2026-12-x--a"), _plan("2026-12-x--b")])]
    assert plan_pre_ops(view, "feat/x", "c", both) is True  # type: ignore[arg-type]


def test_a_plan_that_is_not_the_runs_own_holds() -> None:
    """A plan of another feature, or a path that is no plan folder, never clears the hold."""
    from fr.triage.cursor import plan_pre_ops

    view = _PlanView({"2026-12-other--a": _POST, "a": _POST})
    foreign = [(_RUN, [_plan("2026-12-other--a")])]
    assert plan_pre_ops(view, "feat/x", "c", foreign) is True  # type: ignore[arg-type]
    elsewhere = [(_RUN, [f"{ARTIFACT_ROOT}/specs/a"])]
    assert plan_pre_ops(view, "feat/x", "c", elsewhere) is True  # type: ignore[arg-type]


@pytest.mark.parametrize("slug", ["..", ".", "", ".hidden", "a/b"])
def test_a_hostile_plan_name_holds_without_raising(slug: str) -> None:
    from fr.triage.cursor import plan_pre_ops

    view = _PlanView({})
    assert plan_pre_ops(view, "feat/x", "c", [("r", [_plan(slug)])]) is True  # type: ignore[arg-type]
    assert view.commits == [], "nothing is read for a name no plan folder has"


def test_an_error_inside_the_ops_read_holds(monkeypatch: pytest.MonkeyPatch) -> None:
    import fr.ops.load
    from fr.triage.cursor import plan_pre_ops

    def boom(*_a: object, **_k: object) -> object:
        raise RuntimeError("boom")

    monkeypatch.setattr(fr.ops.load, "plan_op_promotion", boom)
    view = _PlanView({"2026-12-x--a": _POST})
    assert plan_pre_ops(view, "feat/x", "c", [(_RUN, [_plan("2026-12-x--a")])]) is True  # type: ignore[arg-type]


def test_a_real_plan_folders_meta_file_does_not_hold() -> None:
    from fr.triage.cursor import plan_pre_ops

    view = _PlanView({"2026-12-x--a": {**_POST, "_meta.yaml": "x: 1\n", "01.yaml": "y: 2\n"}})
    assert plan_pre_ops(view, "feat/x", "c", [(_RUN, [_plan("2026-12-x--a")])]) is False  # type: ignore[arg-type]
    hidden = _PlanView({"2026-12-x--a": {**_POST, ".hidden": "z"}})
    assert plan_pre_ops(hidden, "feat/x", "c", [(_RUN, [_plan("2026-12-x--a")])]) is True  # type: ignore[arg-type]


def test_the_cursor_and_its_plan_are_read_at_one_pinned_commit() -> None:
    """Under quiet the run files and the plan are read at the placement commit resolved once,
    so a plan changed after the cursor was read cannot clear the hold."""
    from fr.triage.cursor import read_cursor
    from fr.triage.model import PullRequest

    run = (f"run: {_RUN}\nbranch: feat/x\ncursor: deliver\nworkflow: w\nstarted: s\n"
           "steps:\n  plan:\n    state: done\n    emitted: {plan: plans/a}\n"
           "  deliver:\n    state: pending\n")  # fmt: skip
    view = _PlanView({"2026-12-x--a": _POST}, runs={f"{_RUN}.yaml": run})

    class Clone:
        def reach_failure(self, oid: str, ref: str) -> str:
            return ""

        def view(self) -> object:
            return view

    pr = PullRequest(repo="o/r", number=1, title="t", state="OPEN", is_draft=False, url="u",
                     head_ref="feat/x", head_oid="h" * 40)  # fmt: skip
    got = read_cursor(Clone(), pr)  # type: ignore[arg-type]
    assert got.read == "read" and got.position is not None, got
    assert got.position.pre_ops is False
    assert view.commits and set(view.commits) == {"pinned-sha"}


def test_the_driver_keys_its_cursor_memo_on_the_placement_commit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A memo kept on the head alone would keep a verdict read before the plan changed."""
    from types import SimpleNamespace

    import fr.triage.wave_driver_reach as reach
    from fr.triage.model import CursorAnswer, PullRequest

    tips = iter(["t1", "t1", "t2"])
    reads: list[str] = []
    monkeypatch.setattr(reach, "placement_tip", lambda _c: next(tips))

    def answer(pr: PullRequest, _open: object, *, cutover: object) -> CursorAnswer:
        reads.append(pr.head_oid)
        return CursorAnswer(None, "read")

    monkeypatch.setattr(reach, "answer_at", answer)
    driver = SimpleNamespace(_cursors={}, path_of=lambda _r: "p", _reader=lambda _r: object(),
                             _report_once=lambda *_a: None)  # fmt: skip
    pr = PullRequest(repo="o/r", number=1, title="t", state="OPEN", is_draft=False, url="u",
                     head_ref="feat/x", head_oid="h")  # fmt: skip
    for _ in range(3):
        reach.ReachMixin.cursor_at(driver, pr)  # type: ignore[arg-type]
    assert len(reads) == 2, "read again once the placement commit moved"


# -- lens l-errors-r2: an old long tester hold passes when its `-passed` fits ---------------


def test_an_old_long_tester_hold_passes_in_its_own_spelling() -> None:
    """`gate:tester@<31>-passed` is 50 characters: it fits, so a hold fr wrote before R29a
    passes; without that hold the refusal names tester and the way out, never ops-post."""
    import pytest
    from fr.labels import pass_spelling

    hold = f"gate:tester@{ENV_31}"
    assert pass_spelling(f"tester@{ENV_31}", [hold]) == (hold, f"{hold}-passed")
    assert len(f"{hold}-passed") == 50
    with pytest.raises(ValueError) as raised:
        pass_spelling(f"tester@{ENV_31}", [])
    assert "tester" in str(raised.value) and "ops-post" not in str(raised.value)
    assert "by hand" in str(raised.value)
    with pytest.raises(ValueError, match="by hand"):  # 51 characters: never written
        pass_spelling(f"ops-post@{ENV_30}", [f"gate:ops-post@{ENV_30}"])


def _fake_forge(monkeypatch: Any, tmp_path: Path, labels: list[str]) -> Any:
    """A merged PR #5 of o/r carrying *labels*, run from an empty checkout."""
    import subprocess

    from fr.commands import gate_cmd

    from tests.unit.fakes import FakeGhClient

    checkout = tmp_path / "checkout"
    checkout.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(checkout)], check=True)
    monkeypatch.chdir(checkout)
    fake = FakeGhClient()
    fake.prs[("o/r", 5)] = {
        "state": "MERGED", "draft": False, "head_ref": "feat/x", "base_ref": "main",
        "mergeable": "UNKNOWN", "title": "t", "body": "b", "labels": list(labels),
    }  # fmt: skip
    monkeypatch.setattr(gate_cmd, "client_for_target", lambda *a: fake)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: None)
    return fake


def test_gate_pass_passes_an_old_long_tester_hold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    hold = f"gate:tester@{ENV_30}"
    fake = _fake_forge(monkeypatch, tmp_path, [hold])
    res = CliRunner().invoke(app, ["gate", "pass", "--repo", "o/r", "--pr", "5", "--notes", "n",
                                   "--gate", f"tester@{ENV_30}", "--yes"])  # fmt: skip
    # the environment's length no longer refuses up front: the pass goes on to the gate order
    assert "29 characters" not in res.output and "no run resolves" in res.output, res.output
    from fr.verification.labels import pass_gate

    pass_gate(fake, "o/r", 5, f"tester@{ENV_30}", why="w", comment=False,
              labels=[hold], envs=(ENV_30,))  # fmt: skip
    edits = [(c[1]["add"], c[1]["remove"]) for c in fake.calls if c[0] == "edit_pr_labels"]
    assert edits == [(frozenset({f"{hold}-passed"}), frozenset({hold}))]


# -- lens l-errors-r7: a doubt that holds the merge says what could not be read -------------


def test_each_doubt_about_the_plan_carries_its_cause(monkeypatch: pytest.MonkeyPatch) -> None:
    """`plan_pre_ops_read` keeps failing closed (True) on every doubt, and names it; a plan
    that has a pre-merge op holds with no doubt at all."""
    import fr.ops.load
    from fr.triage.cursor import plan_pre_ops_read

    view = _PlanView({"2026-12-x--a": _POST, "2026-12-x--b": _PRE})
    own = [(_RUN, [_plan("2026-12-x--a")])]
    assert plan_pre_ops_read(view, "feat/x", "c", own) == (False, None)  # type: ignore[arg-type]
    pre = [(_RUN, [_plan("2026-12-x--b")])]
    assert plan_pre_ops_read(view, "feat/x", "c", pre) == (True, None)  # type: ignore[arg-type]
    for runs, cause in [
        ([], "no run"),
        ([(_RUN, [])], "emitted no plan"),
        ([(_RUN, [_plan("2026-12-other--a")])], "not the run's own"),
        ([(_RUN, [_plan("2026-12-x--gone")])], "the plan file is missing"),
    ]:
        held, why = plan_pre_ops_read(view, "feat/x", "c", runs)  # type: ignore[arg-type]
        assert held is True and why is not None and cause in why, (runs, why)

    def boom(*_a: object, **_k: object) -> object:
        raise RuntimeError("the ops file is torn")

    monkeypatch.setattr(fr.ops.load, "plan_op_promotion", boom)
    held, why = plan_pre_ops_read(view, "feat/x", "c", own)  # type: ignore[arg-type]
    # the class alone: an error's text may hold a path or a remote URL (security scan)
    assert held is True and why == "a read failed (RuntimeError)"


def test_the_board_and_the_queue_name_the_plan_read_that_failed() -> None:
    from fr.triage.lanes import lane_of
    from fr.triage.model import CursorPosition
    from fr.triage.readiness import gated_why

    from tests.unit.test_triage_board_lanes import _cursor, _open
    from tests.unit.test_wave_queue_planner import _batch, _live, _qs

    cursor = {**_cursor("none"), "pre_ops": True, "pre_ops_unread": "plan a: HTTP 502"}
    f, jd = _open(cursor, labels=["approved-fr", _OLD_HOLD])
    verdict = lane_of(jd.batches[0], f)
    assert verdict is not None and "plan a: HTTP 502" in verdict.reason

    d = _batch("d", 2)
    live = {"d": _live(101, "head-d", labels=(_OLD_HOLD,))}
    position = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=True,
                              pre_ops_unread="plan a: HTTP 502")  # fmt: skip
    qs = _qs([d], {"d": "pr-open"}, live=live, numbers={"d": 101},
             cursors={"d": ("head-d", position, "read")})  # fmt: skip
    assert "plan a: HTTP 502" in gated_why(d.id, live["d"], qs)  # type: ignore[arg-type]
