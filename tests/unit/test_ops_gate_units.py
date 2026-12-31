"""The DevOps stage as two units (spec 2026-12-09-gates-and-queue R29c, R29f):
`fr ops gate --gate ops-pre` runs stages 1-2 and never waits for the merge; `--gate
ops-post[@<env>]` runs stage 3 at the head the forge says merged and that instance's stages
4-6, and nothing else."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.ops.gate import POST_UNIT, PRE_UNIT, STAGES, run

from tests.unit.test_ops_gate import (
    PLAN,
    FakeForge,
    _gate,
    _host,
    _labelled,
    _pre_merge_closed,
    _record_stages,
)
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture


def test_the_stages_split_into_a_pre_and_a_post_unit() -> None:
    assert [s.number for s in PRE_UNIT] == [1, 2]
    assert [s.number for s in POST_UNIT] == [3, 4, 5, 6, 7, 8]
    assert STAGES == (*PRE_UNIT, *POST_UNIT)


def test_the_pre_unit_passes_ops_pre_and_does_not_wait_for_the_merge(ops_root: Path) -> None:
    gate, host, tree, forge, prompt, said = _gate(ops_root, forge=FakeForge(queue_lands=False))
    result = run(gate, "ops-pre")
    assert result.ok and not result.waiting and result.ran == (1, 2), said
    assert _labelled(forge, "gate:ops-pre-passed")
    assert any("fr ops gate --run run-1 --gate ops-post" in line for line in said)
    assert _host(ops_root).stages() == {1}


def test_a_plan_with_no_pre_merge_op_passes_nothing(ops_root: Path) -> None:
    (ops_root / PLAN / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - {id: post, summary: after, phase: post-merge}\n"
    )
    gate, host, tree, forge, prompt, said = _gate(ops_root, forge=FakeForge(queue_lands=False))
    result = run(gate, "ops-pre")
    assert result.ok and result.ran == (1,), said
    assert not _labelled(forge, "gate:ops-pre-passed")
    assert any("no pre-merge op" in line for line in said)


def test_the_post_unit_runs_stage_3_and_its_instance_only(ops_root: Path) -> None:
    _record_stages(ops_root, 1)
    _pre_merge_closed(ops_root)
    gate, host, tree, forge, prompt, said = _gate(ops_root, up=True,
                                                  forge=FakeForge(state="MERGED"))  # fmt: skip
    result = run(gate, "ops-post")
    assert result.ok, said
    assert result.ran == (3, 4, 5, 6)
    assert 7 not in _host(ops_root).stages() and 8 not in _host(ops_root).stages()


def test_the_post_unit_refuses_an_unmerged_pr(ops_root: Path) -> None:
    _record_stages(ops_root, 1)
    gate, host, tree, forge, prompt, said = _gate(ops_root, up=True,
                                                  forge=FakeForge(state="OPEN"))  # fmt: skip
    result = run(gate, "ops-post")
    assert not result.ok and result.failed == 3 and result.code == 2
    assert "not merged" in result.why


def test_the_post_unit_refuses_an_instance_the_run_does_not_have(ops_root: Path) -> None:
    _record_stages(ops_root, 1)
    gate, host, tree, forge, prompt, said = _gate(ops_root, up=True,
                                                  forge=FakeForge(state="MERGED"))  # fmt: skip
    result = run(gate, "ops-post@prod")
    assert not result.ok and result.code == 2 and "ops-post@prod" in result.why


@pytest.mark.parametrize(
    ("given", "unit"),
    [
        ("ops-pre", "ops-pre"),
        ("ops-post", "ops-post"),
        ("ops-post@prod", "ops-post@prod"),
        ("devops@prod", "ops-post@prod"),
    ],  # fmt: skip
)
def test_the_gate_option_reads_both_units(given: str, unit: str) -> None:
    from fr.commands.ops_gate_cmd import _gate_unit

    assert _gate_unit(given) == unit


@pytest.mark.parametrize("given", ["tester", "ops-pre@prod", "nonsense!"])
def test_the_gate_option_refuses_anything_else(given: str) -> None:
    import typer
    from fr.commands.ops_gate_cmd import _gate_unit

    with pytest.raises((typer.Exit, SystemExit)):
        _gate_unit(given)


def test_the_post_unit_starts_on_a_host_with_no_state(ops_root: Path) -> None:
    """R29f: another host, an empty `HostGateState`: the unit reads the merged PR from the
    forge and never this host's stage-1 head."""
    _pre_merge_closed(ops_root)
    forge = FakeForge(state="MERGED", passed=False)
    forge.pr["head_oid"] = "f" * 40
    forge.passed_at("f" * 40)  # the pre-merge unit passed on another host
    gate, host, tree, forge, prompt, said = _gate(ops_root, forge=forge)
    tree.here = lambda shas: False  # type: ignore[method-assign]  # nor that head's commit
    result = run(gate, "ops-post")
    assert result.ok, said
    assert result.ran == (1, 3, 4, 5, 6)


# -- ops profile scoping (R29f) -------------------------------------------------------------


def test_a_profile_with_no_gates_serves_every_gate() -> None:
    from fr.ops.profile import unserved

    profiles = {"ops": {"ops": True}}
    assert unserved(profiles, "ops", "ops-pre") is None
    assert unserved(profiles, "ops", "ops-post@prod") is None


def test_a_profile_with_gates_serves_only_those_it_names() -> None:
    from fr.ops.profile import unserved

    profiles = {"prod": {"ops": True, "gates": ["ops-post@prod"]}}
    assert unserved(profiles, "prod", "ops-post@prod") is None
    why = unserved(profiles, "prod", "ops-post@staging")
    assert why is not None and "ops-post@staging" in why and "--profile" in why
    assert unserved(profiles, "prod", "ops-pre") is not None


def test_a_malformed_gates_list_serves_nothing() -> None:
    from fr.ops.profile import gates_problem, unserved

    assert gates_problem({"gates": "ops-pre"}) is not None
    assert gates_problem({"gates": []}) is not None
    assert gates_problem({"gates": ["tester"]}) is not None
    assert gates_problem({"gates": ["ops-pre", "ops-post@prod"]}) is None
    assert unserved({"p": {"gates": ["tester"]}}, "p", "tester") is not None


def test_the_profiles_validator_names_a_bad_gates_list(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_profiles

    path = tmp_path / "profiles.yaml"
    path.write_text(
        "schema_version: 3\nforge: {type: github, host: github.com}\nprofiles:\n"
        "  ops: {ops: true, gates: [tester]}\n  fine: {ops: true, gates: [ops-pre]}\n"
    )
    problems = validate_profiles(path)
    assert any("profile `ops`" in p and "tester" in p for p in problems), problems
    assert not any("profile `fine`" in p for p in problems)


@pytest.mark.parametrize(
    "head",
    ["schema_version: 3\nforge: {type: github, host: github.com}\n", "schema_version: 1\n"],
    ids=["version-2", "version-1"],
)
def test_the_profiles_validator_names_a_malformed_reach_at_every_version(
    tmp_path: Path, head: str
) -> None:
    from fr.artifacts.structure import validate_profiles

    path = tmp_path / "profiles.yaml"
    path.write_text(
        head + "profiles:\n  far: {reach: ['https://api.example.com:443']}\n"
        "  near: {reach: ['api.example.com:443']}\n  none: {reach: []}\n"
    )
    problems = validate_profiles(path)
    assert any("profile `far`" in p and "https://api.example.com:443" in p for p in problems)
    assert not any("profile `near`" in p or "profile `none`" in p for p in problems), problems


# -- landing order (R29d) -------------------------------------------------------------------


def test_landed_reads_the_first_parent_log_oldest_first() -> None:
    from fr.ops.order import landed

    log = ["release: v1.2.3", "feat: c (#12)", "Merge pull request #11 from x/y", "fix: a (#10)"]
    assert landed(log) == [10, 11, 12]


def test_an_earlier_held_instance_orders_against_the_same_or_an_unscoped_one() -> None:
    from fr.ops.order import holding

    order = [10, 11]
    assert holding(order, 11, "ops-post@prod", {10: {"ops-post@prod"}}) == [
        (10, ("ops-post@prod",))
    ]
    # an unscoped ops-post of 10 orders against every instance of 11, and the reverse
    assert holding(order, 11, "ops-post@prod", {10: {"ops-post"}}) == [(10, ("ops-post",))]
    assert holding(order, 11, "ops-post", {10: {"ops-post@staging"}}) == [
        (10, ("ops-post@staging",))
    ]
    # another environment, a passed instance (not held) or a later PR does not
    assert holding(order, 11, "ops-post@prod", {10: {"ops-post@staging"}}) == []
    assert holding(order, 11, "ops-post@prod", {10: set()}) == []
    assert holding(order, 10, "ops-post@prod", {11: {"ops-post@prod"}}) == []
    assert holding(order, 11, "ops-post@prod", {10: {"tester@prod"}}) == []


def test_earlier_open_reads_the_forge_and_git_alone() -> None:
    from fr.ops.order import OrderWindow, earlier_open

    class Forge:
        def list_label_names(self, repo: str, prefix: str) -> list[str]:
            return ["gate:ops-post@prod", "gate:ops-post@prod-passed", "gate:tester"]

        def list_merged_prs_by_label(
            self, repo: str, label: str, limit: int, **kw: object
        ) -> list[dict]:
            assert label in ("gate:ops-post@prod", "gate:ops-post@prod-passed")
            return [
                {"number": 10, "labels": [{"name": "gate:ops-post@prod"}]},
                {"number": 9, "labels": ["gate:ops-post@prod", "gate:ops-post@prod-passed"]},
            ]

        # #9's pass counts: fr's login added it and wrote its comment (R7)
        def label_events(self, repo: str, number: int) -> list[dict]:
            return [{"event": "labeled", "label": "gate:ops-post@prod-passed", "actor": "op",
                     "created_at": "2026-12-01T00:00:00Z"}]  # fmt: skip

        def repo_permission(self, repo: str, login: str) -> str:
            return "write"

        def list_issue_comments(self, repo: str, number: int) -> list[dict]:
            return [{"body": "<!-- fr:gate-pass ops-post@prod -->", "author": "op"}]

        def read_file(self, repo: str, path: str) -> str:
            raise RuntimeError("HTTP 404: Not Found")

    log = ["x (#11)", "y (#10)", "z (#9)"]
    got = earlier_open(
        "o/r", 11, "ops-post@prod", forge=Forge(), window=OrderWindow, git=lambda: log
    )
    assert got == [(10, ("ops-post@prod",))]


def _ordered(ops_root: Path, earlier: list[tuple[int, tuple[str, ...]]], **kw: object):
    _record_stages(ops_root, 1)
    _pre_merge_closed(ops_root)
    gate, host, tree, forge, prompt, said = _gate(ops_root, up=True,
                                                  forge=FakeForge(state="MERGED"))  # fmt: skip
    gate.order = lambda instance: list(earlier)
    recorded: list[tuple[str, int, str]] = []
    gate.record_skip = lambda i, n, why: recorded.append((i, n, why))
    for k, v in kw.items():
        setattr(gate, k, v)
    return gate, said, recorded


def test_the_post_unit_waits_for_an_earlier_prs_open_ops_and_names_it(ops_root: Path) -> None:
    gate, said, recorded = _ordered(ops_root, [(10, ("ops-post",))])
    result = run(gate, "ops-post")
    assert not result.ok and result.code == 2 and result.ran == (3,)
    assert "PR #10" in result.why and "--before 10" in result.why
    assert recorded == []


def test_before_with_why_records_the_skip_and_lets_it_start(ops_root: Path) -> None:
    gate, said, recorded = _ordered(ops_root, [(10, ("ops-post",))], skip=(10, "hotfix first"))
    result = run(gate, "ops-post")
    assert result.ok and result.ran == (3, 4, 5, 6), said
    assert recorded == [("ops-post", 10, "hotfix first")]


def test_before_a_pr_that_holds_nothing_records_nothing(ops_root: Path) -> None:
    gate, said, recorded = _ordered(ops_root, [], skip=(10, "why"))
    result = run(gate, "ops-post")
    assert not result.ok and "PR #10 holds no open post-merge op" in result.why
    assert recorded == []


def test_an_unreadable_order_refuses(ops_root: Path) -> None:
    gate, said, recorded = _ordered(ops_root, [])

    def boom(instance: str) -> list[tuple[int, tuple[str, ...]]]:
        raise RuntimeError("HTTP 502")

    gate.order = boom
    result = run(gate, "ops-post")
    assert not result.ok and result.code == 2 and "HTTP 502" in result.why


def test_before_without_why_is_refused() -> None:
    import typer
    from fr.commands.ops_gate_cmd import gate as gate_cmd
    from typer.testing import CliRunner

    app = typer.Typer()
    app.command()(gate_cmd)
    res = CliRunner().invoke(app, ["--run", "r", "--gate", "ops-post", "--before", "10"])
    assert res.exit_code == 2 and "--before needs --why" in res.output


def test_an_order_skip_is_recorded_beside_the_passes_at_schema_2() -> None:
    from fr.verification.gate_passes import OrderSkip, appended, parse

    one = "schema_version: 1\npasses:\n  - {gate: tester, walks: ran, at: '2026', pr: 5}\n"
    out = appended(one, OrderSkip(gate="ops-post@prod", before=10, why="hotfix", at="2026"))
    found = parse(out)
    assert found.schema_version == 2 and len(found.passes) == 1
    assert found.skips[0].before == 10 and found.skips[0].kind == "order-skip"
    with pytest.raises(ValueError, match="schema_version 2"):
        parse("schema_version: 1\nskips:\n  - {gate: ops-post, before: 1, why: w, at: x}\n")
    with pytest.raises(ValueError):
        OrderSkip(gate="tester", before=1, why="w", at="x")
    with pytest.raises(ValueError):
        OrderSkip(gate="ops-post", before=1, why=" ", at="x")


def test_the_gate_pass_kind_moves_to_2_by_a_registered_stamp_only_hop(tmp_path: Path) -> None:
    from fr.artifacts import gate_pass_skips
    from fr.artifacts.runner import MIGRATIONS

    assert MIGRATIONS.kind("gate-pass").current_version == 2
    assert [(m.from_version, m.to_version) for m in MIGRATIONS.chain("gate-pass", 1)] == [(1, 2)]
    fine = tmp_path / "gate-passes.yaml"
    fine.write_text("schema_version: 1\npasses: []\n")
    gate_pass_skips._stamp_only(fine)  # nothing to change, nothing refused
    spliced = tmp_path / "spliced.yaml"
    spliced.write_text(
        "schema_version: 1\nskips:\n  - {gate: ops-post, before: 1, why: w, at: x}\n"
    )
    before = spliced.read_bytes()
    with pytest.raises(ValueError, match="skips"):
        gate_pass_skips._stamp_only(spliced)
    assert spliced.read_bytes() == before


def test_a_listing_at_its_limit_refuses_naming_the_limit() -> None:
    """Security review of R29d: a held PR beyond the read's limit would be unseen, so a
    listing that reaches the limit is a refusal, never a clear order."""
    from fr.ops.order import MERGED_LIMIT, OrderReadError, OrderWindow, earlier_open

    class Full:
        def list_label_names(self, repo: str, prefix: str) -> list[str]:
            return ["gate:ops-post"]

        def list_merged_prs_by_label(
            self, repo: str, label: str, limit: int, **kw: object
        ) -> list[dict]:
            return [{"number": n, "labels": []} for n in range(limit)]

    with pytest.raises(OrderReadError, match=str(MERGED_LIMIT)):
        earlier_open(
            "o/r", 11, "ops-post", forge=Full(), window=OrderWindow, git=lambda: ["x (#11)"]
        )


def test_the_order_never_counts_an_ops_pre_label_pass_or_hold() -> None:
    """Security review of R29d (b): the order reads `ops-post` instances alone; an
    `ops-pre` label, passed or not, verified or not, is not an order matter (its pass is
    verified by the post-merge unit's own `merged_head`)."""
    from fr.ops.order import OrderWindow, earlier_open

    class Forge:
        def list_label_names(self, repo: str, prefix: str) -> list[str]:
            return ["gate:ops-pre", "gate:ops-pre-passed", "gate:ops-post@prod"]

        def list_merged_prs_by_label(
            self, repo: str, label: str, limit: int, **kw: object
        ) -> list[dict]:
            assert label == "gate:ops-post@prod", "no ops-pre label is listed for the order"
            return [{"number": 10, "labels": ["gate:ops-pre", "gate:ops-pre-passed",
                                              "gate:ops-post@prod"]}]  # fmt: skip

    got = earlier_open(
        "o/r",
        11,
        "ops-post@prod",
        forge=Forge(),
        window=OrderWindow,
        git=lambda: ["a (#11)", "b (#10)"],
    )
    assert got == [(10, ("ops-post@prod",))]


def test_a_plain_pass_stays_at_schema_1_and_only_a_skip_stamps_2() -> None:
    """p3-r6: a released fr reads a pass file with no skip; only a skip needs schema 2."""
    from fr.verification.gate_passes import GatePassEntry, OrderSkip, appended, parse

    plain = appended(None, GatePassEntry(gate="tester", walks="ran", at="2026", pr=5))
    assert parse(plain).schema_version == 1 and "skips" not in plain
    again = appended(plain, GatePassEntry(gate="ops-post", walks="ran", at="2026", pr=5))
    assert parse(again).schema_version == 1
    skipped = appended(again, OrderSkip(gate="ops-post", before=4, why="w", at="2026"))
    assert parse(skipped).schema_version == 2
    after = appended(skipped, GatePassEntry(gate="tester", walks="ran", at="2027", pr=5))
    assert parse(after).schema_version == 2 and len(parse(after).skips) == 1


def test_a_skip_less_pass_file_at_1_is_current_and_a_spliced_one_is_stale(tmp_path: Path) -> None:
    """p3-r6: the stamp reader reads a file with no skip as current, so validation never calls
    a plain pass file stale; a file stamped 1 that holds `skips:` stays at 1 for the hop."""
    from fr.artifacts.runner import MIGRATIONS

    kind = MIGRATIONS.kind("gate-pass")
    plain = tmp_path / "a.yaml"
    plain.write_text("schema_version: 1\npasses: []\n")
    assert kind.read_stamp(plain) == 2
    spliced = tmp_path / "b.yaml"
    spliced.write_text(
        "schema_version: 1\nskips:\n  - {gate: ops-post, before: 1, why: w, at: x}\n"
    )
    assert kind.read_stamp(spliced) == 1


def test_a_gate_without_an_environment_serves_every_environment_of_it() -> None:
    """p3-r9: `gates: [ops-post]` serves `ops-post@prod`; `ops-post@prod` serves only prod."""
    from fr.ops.profile import unserved

    assert unserved({"p": {"gates": ["ops-post"]}}, "p", "ops-post@prod") is None
    assert unserved({"p": {"gates": ["ops-post"]}}, "p", "ops-post") is None
    assert unserved({"p": {"gates": ["ops-post@prod"]}}, "p", "ops-post@staging") is not None
    assert unserved({"p": {"gates": ["ops-post@prod"]}}, "p", "ops-post") is not None
    assert unserved({"p": {"gates": ["ops-post"]}}, "p", "ops-pre") is not None


def test_a_pr_missing_from_the_landing_log_refuses() -> None:
    """p3-r2: a PR the first-parent log does not name has no known place; it never reads as
    landed after everything."""
    from fr.ops.order import OrderReadError, OrderWindow, earlier_open

    class Forge:
        def list_label_names(self, repo: str, prefix: str) -> list[str]:
            return ["gate:ops-post"]

        def list_merged_prs_by_label(
            self, repo: str, label: str, limit: int, **kw: object
        ) -> list[dict]:
            return [{"number": 10, "labels": ["gate:ops-post"]}]

    with pytest.raises(OrderReadError, match="#11"):
        earlier_open(
            "o/r", 11, "ops-post", forge=Forge(), window=OrderWindow, git=lambda: ["b (#10)"]
        )


def test_the_command_reads_the_landing_log_to_its_end() -> None:
    """p3-r2: no cap on the first-parent read, so a held PR further back is never cut off."""
    import inspect

    from fr.commands import ops_gate_cmd

    source = inspect.getsource(ops_gate_cmd._landing_order)
    assert "--max-count" not in source and "-n" not in source.split("git(")[1].split(")")[0]


def test_the_whole_stage_run_keeps_the_landing_order(ops_root: Path) -> None:
    """p3-r1: with no `--gate`, the post-merge stages keep R29d's order too: an earlier
    landed PR that holds the instance refuses, naming it, before stage 4."""
    gate, said, recorded = _ordered(ops_root, [(10, ("ops-post",))])
    result = run(gate)
    assert not result.ok and result.code == 2 and result.failed == 4, said
    assert "PR #10" in result.why and 4 not in _host(ops_root).stages()


def test_the_whole_stage_run_runs_only_the_units_its_profile_serves(ops_root: Path) -> None:
    """p3-r1: with no `--gate`, profile scoping applies to every unit the run reaches: a
    profile serving `ops-pre` alone stops at the first post-merge stage, naming the gate."""
    from fr.ops.profile import unserved

    gate, said, recorded = _ordered(ops_root, [])
    profiles = {"ops": {"ops": True, "gates": ["ops-pre"]}}
    gate.serves = lambda unit, any_env: unserved(profiles, "ops", unit, any_env=any_env)
    result = run(gate)
    assert not result.ok and result.code == 2 and result.failed == 3, said
    assert "serves ops-pre, not ops-post" in result.why
    assert 3 not in _host(ops_root).stages()
    profiles["ops"]["gates"] = ["ops-post@prod"]
    assert unserved(profiles, "ops", "ops-post", any_env=True) is None  # stage 3 serves prod
    assert unserved(profiles, "ops", "ops-post", any_env=False) is not None


def test_a_recorded_skip_is_read_back_and_lets_the_instance_start(ops_root: Path) -> None:
    """p3-r7: a skip recorded by an earlier `--before` (in `after-merge/gate-passes.yaml`) is
    read back, so a later run of the same instance does not wait for that PR again."""
    gate, said, recorded = _ordered(ops_root, [(10, ("ops-post",))])
    gate.skipped = lambda instance: {10} if instance == "ops-post" else set()
    result = run(gate, "ops-post")
    assert result.ok and result.ran == (3, 4, 5, 6), said
    assert recorded == []


def test_a_rerun_with_before_does_not_record_the_skip_twice(ops_root: Path) -> None:
    """p3-r7: `--before 10` again, when the skip of PR 10 is already recorded, appends no
    second entry."""
    gate, said, recorded = _ordered(ops_root, [(10, ("ops-post",))], skip=(10, "again"))
    gate.skipped = lambda instance: {10}
    result = run(gate, "ops-post")
    assert result.ok, said
    assert recorded == []
    assert any("already recorded" in line for line in said)


def test_recorded_skips_are_read_from_the_feature_after_merge_file(tmp_path: Path) -> None:
    """p3-r7: the reader keeps only this instance's skips."""
    from fr.ops.placement_writes import skips_in
    from fr.verification.gate_passes import OrderSkip, appended

    text = appended(None, OrderSkip(gate="ops-post@prod", before=10, why="w", at="x"))
    text = appended(text, OrderSkip(gate="ops-post", before=11, why="w", at="x"))
    assert skips_in(text, "ops-post@prod") == {10}
    assert skips_in(text, "ops-post") == {11}
    assert skips_in(None, "ops-post") == set()


def test_a_held_ops_pre_with_no_pre_merge_op_is_passed_with_nothing_to_run(ops_root: Path) -> None:
    """p3-r8, decision: a PR that carries `gate:ops-pre` while its plan has no pre-merge op
    would otherwise never pass (the board and the queue hold it on the label). The pre-merge
    unit passes it as R29c passes any (no pre-merge op open, the operator confirms, the
    marker, a write-access label), saying there was nothing to run."""
    (ops_root / PLAN / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - {id: post, summary: after, phase: post-merge}\n"
    )
    forge = FakeForge(queue_lands=False)
    forge.pr["labels"] = [*forge.pr["labels"], "gate:ops-pre"]
    gate, host, tree, forge, prompt, said = _gate(ops_root, forge=forge)
    result = run(gate, "ops-pre")
    assert result.ok and result.ran == (1, 2), said
    assert _labelled(forge, "gate:ops-pre-passed")
    assert any("nothing to run" in line for line in said)


def test_with_no_pre_merge_op_an_unread_label_set_refuses(ops_root: Path) -> None:
    """p3-r8: whether `gate:ops-pre` holds the PR is read from its labels; unread refuses."""
    (ops_root / PLAN / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - {id: post, summary: after, phase: post-merge}\n"
    )
    forge = FakeForge(queue_lands=False)
    forge.pr["labels"] = None
    gate, host, tree, forge, prompt, said = _gate(ops_root, forge=forge)
    result = run(gate, "ops-pre")
    assert not result.ok and result.code == 2 and "labels could not be read" in result.why


@pytest.mark.parametrize("bad", ["gate:DevOps", "gate:Ops-Post", "gate:ops-post@Prod"])
def test_an_earlier_malformed_or_case_variant_hold_holds_every_instance(bad: str) -> None:
    """Lens l-errors-r8 (super-fr#1833): a hold fr cannot read as an instance is read as the
    unscoped `ops-post`, so it holds every later instance, as `gate_held` reads it."""
    from fr.ops.order import OrderWindow, earlier_open

    class Forge:
        def list_label_names(self, repo: str, prefix: str) -> list[str]:
            return [bad, "gate:tester"]

        def list_merged_prs_by_label(
            self, repo: str, label: str, limit: int, **kw: object
        ) -> list[dict]:
            return [{"number": 10, "labels": [{"name": bad}]}] if label == bad else []

    log = ["x (#11)", "y (#10)"]
    got = earlier_open(
        "o/r", 11, "ops-post@staging", forge=Forge(), window=OrderWindow, git=lambda: log
    )
    assert got == [(10, ("ops-post",))]
