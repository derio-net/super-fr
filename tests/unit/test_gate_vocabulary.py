"""Gate names have one definition (spec 2026-11-16 architecture-review-sweep, R9).

`fr.gates` owns the names. The remap value of `.fr/triage.yaml`'s `exit:`, the
strategy manifest's `gate:`, the step tag of a Test Plan line and the ops stub's
leading tag all derive from it. The pinned error lists and JSON schemas below were
captured from the hand-written literals BEFORE they were replaced; they keep the
derived annotations byte-compatible with what an author sees today.
"""

from __future__ import annotations

import re
from typing import Any, Literal, get_args, get_origin

import pytest
from fr.gates import GATES
from fr.ops.stub import _LEAD_RE
from fr.spec import _TAG_RE
from fr.triage.model import ExitBlock
from fr.verification.model import StrategyManifest
from pydantic import ValidationError

pytestmark = pytest.mark.own_artifacts  # the figure test reads scripts/site/figures

_OLD = "dev" + "ops"  # the old gate name (R29b), spelled apart


def _errors(exc: ValidationError) -> list[tuple[str, str]]:
    return [(e["type"], e["msg"]) for e in exc.errors()]


def accepted(annotation: Any) -> frozenset[str]:
    """Every string a (possibly nested) annotation admits."""
    if get_origin(annotation) is Literal:
        return frozenset(a for a in get_args(annotation) if isinstance(a, str))
    if get_origin(annotation) is dict:
        return accepted(get_args(annotation)[1])
    raise AssertionError(f"not a Literal or dict of one: {annotation!r}")


_EXIT_ERRORS = [
    (
        "literal_error",
        "Input should be 'none', 'developer', 'reviewer', 'tester', 'ops-pre', "
        "'ops-post', 'owner' or 'security'",
    )
]
_STRATEGY_ERRORS = [("literal_error", "Input should be 'none', 'tester' or 'ops-post'")]


def test_pinned_exit_block_error_list() -> None:
    with pytest.raises(ValidationError) as exc:
        ExitBlock(gates={"candidate": "x"})  # type: ignore[dict-item]
    assert _errors(exc.value) == _EXIT_ERRORS


def test_pinned_strategy_gate_error_list() -> None:
    with pytest.raises(ValidationError) as exc:
        StrategyManifest.model_validate(
            {
                "schema": 2,
                "name": "x",
                "kind": "candidate",
                "when": "always",
                "gate": "x",
            }
        )
    gate_errors = [(e["type"], e["msg"]) for e in exc.value.errors() if e["loc"] == ("gate",)]
    assert gate_errors == _STRATEGY_ERRORS


def test_pinned_json_schemas() -> None:
    gates_schema = ExitBlock.model_json_schema()["properties"]["gates"]
    assert gates_schema["additionalProperties"]["enum"] == [
        "none",
        "developer",
        "reviewer",
        "tester",
        "ops-pre",
        "ops-post",
        "owner",
        "security",
    ]
    gate_schema = StrategyManifest.model_json_schema()["properties"]["gate"]
    assert gate_schema["enum"] == ["none", "tester", "ops-post"]
    assert gate_schema["default"] == "none"


def test_pinned_tag_patterns() -> None:
    for tag in ("ops-post", "tester", _OLD):
        assert _TAG_RE.match(f"[{tag}] x")
        assert _LEAD_RE.match(f"1. [{tag}] x").group("lead").endswith(f"[{tag}] ")  # type: ignore[union-attr]
    for other in sorted(GATES - {"ops-post", "tester"}):
        assert _TAG_RE.match(f"[{other}] x") is None
        lead = _LEAD_RE.match(f"1. [{other}] x")
        assert lead is not None and f"[{other}]" not in lead.group("lead")


def _step_tags(pattern: re.Pattern[str]) -> frozenset[str]:
    """Every gate name the Test Plan step-tag pattern accepts."""
    return frozenset(g for g in GATES if pattern.match(f"[{g}] x"))


def _lead_tags(pattern: re.Pattern[str]) -> frozenset[str]:
    """Every gate name the ops stub's leading-tag pattern takes into its lead."""
    out = set()
    for g in GATES:
        m = pattern.match(f"1. [{g}] x")
        if m is not None and f"[{g}]" in m.group("lead"):
            out.add(g)
    return frozenset(out)


def test_tag_patterns_match_exactly_the_post_merge_gates() -> None:
    from fr.gates import POST_MERGE_GATES

    assert _step_tags(_TAG_RE) == POST_MERGE_GATES
    assert _lead_tags(_LEAD_RE) == POST_MERGE_GATES


def test_a_one_sided_tag_pattern_is_reported() -> None:
    """The planted case: a pattern hand-written without one post-merge gate, the
    state a value added to `PostMergeGate` alone would leave behind."""
    from fr.gates import POST_MERGE_GATES

    assert _step_tags(re.compile(r"^\[(ops-post)\]\s+")) != POST_MERGE_GATES
    one_sided = re.compile(r"^(?P<lead>\d+\.\s+(?:\[(?:ops-post)\]\s+)?)")
    assert _lead_tags(one_sided) != POST_MERGE_GATES


def test_post_merge_gate_type_is_the_set() -> None:
    from fr.gates import POST_MERGE_GATES, PostMergeGate

    assert POST_MERGE_GATES == frozenset(get_args(PostMergeGate))


def mismatch(annotation: Any, vocabulary: frozenset[str]) -> frozenset[str]:
    """The names an annotation and a vocabulary do not share (empty when equal)."""
    return accepted(annotation) ^ vocabulary


def test_annotations_derive_from_the_vocabulary() -> None:
    from fr.gates import POST_MERGE_GATES
    from fr.spec import StepGate

    exit_value = ExitBlock.model_fields["gates"].annotation
    assert mismatch(exit_value, GATES | {"none"}) == frozenset()
    strategy_gate = StrategyManifest.model_fields["gate"].annotation
    assert mismatch(strategy_gate, POST_MERGE_GATES | {"none"}) == frozenset()
    assert mismatch(StepGate, POST_MERGE_GATES) == frozenset()


def test_a_divergent_literal_is_reported() -> None:
    """The planted case: the comparison the real assertions use names the extra value
    of a hand-written literal, and the missing one of a short literal."""
    from fr.gates import POST_MERGE_GATES

    planted = Literal["none", "tester", "ops-post", "extra"]
    assert mismatch(planted, POST_MERGE_GATES | {"none"}) == {"extra"}
    assert mismatch(Literal["none", "tester"], POST_MERGE_GATES | {"none"}) == {"ops-post"}


def test_the_step_gate_is_the_post_merge_gate() -> None:
    from fr.gates import PostMergeGate
    from fr.spec import StepGate

    assert StepGate is PostMergeGate


# --- R29b: one reader of the old name, for every carrier ------------------------------
# (spec 2026-12-09-gates-and-queue). The judgements file carries no gate name: its
# batches name kinds and PRs, never a gate, so it is no carrier.


def _spec_section(line: str) -> str:
    return f"# S\n\n## Verification\n\nstrategy: candidate\nenvironments: prod\n{line}\n"


def _read_spec_gate(text: str) -> str | None:
    from fr.verification.spec_section import parse_section

    found = parse_section(text)
    assert found is not None
    return found.gate


def _read_spec_row_gate(text: str) -> str | None:
    from fr.verification.spec_section import parse_section

    found = parse_section(text)
    assert found is not None
    return found.row_gates["r1"]


def _read_step_tag(text: str) -> str | None:
    from fr.spec import _step

    return _step(1, text).gate


def _decision(**kw: Any) -> Any:
    from fr.journal.model import JournalEntry

    base: dict[str, Any] = {
        "kind": "decision",
        "scope": "spec",
        "id": "d1",
        "created": "2026-10-14T00:00:00+00:00",
        "title": "t",
        "body": "b",
    }
    return JournalEntry(**{**base, **kw})


def _read_journal_token(name: str) -> str | None:
    from fr.journal.model import parse_journal, serialize_entry

    text = serialize_entry(_decision(gate="owner")).replace("gate=owner", f"gate={name}")
    return parse_journal(text)[0].gate


def _read_baseline(name: str) -> tuple[str, str]:
    from fr.verification.baseline import BASELINE_ID, ExitSnapshot, baseline_body, read_baseline

    body = baseline_body(ExitSnapshot("candidate", name, {"r1": "candidate"}, {"r1": name}))
    found = read_baseline([_decision(id=BASELINE_ID, body=body)])
    assert found is not None
    return found.run_gate, found.row_gates["r1"]


def _read_strategy(name: str) -> str:
    return StrategyManifest.model_validate(
        {
            "verification": "x",
            "schema": 2,
            "when": "post-merge",
            "driver": "operator",
            "gate": name,
        }
    ).gate


def _read_remap(name: str) -> str:
    return ExitBlock(gates={"candidate": name}).gates["candidate"]  # type: ignore[dict-item]


def _read_facts_config(name: str) -> str:
    from fr.triage.model import TriageConfig

    config = TriageConfig.model_validate({"exit": {"gates": {"candidate": name}}})
    assert config.exit is not None
    return config.exit.gates["candidate"]


def _read_stub_lead(name: str) -> str:
    from fr.ops.stub import propose

    spec = f"# X\n\n## Test Plan\n\n1. [{name}] converge with `make up`\n\n## After\n"
    _ops, edits = propose(spec, set(), {"ops-post"})
    return edits[0].new


def _read_backfill_plan(name: str) -> str | None:
    from fr.gatebackfill.model import PlanEntry

    return PlanEntry.model_validate({"key": "plan:x#p1", "gate": name}).gate


def _read_gate_pass_record(name: str) -> str:
    from fr.verification.gate_passes import parse

    text = (
        "schema_version: 1\npasses:\n"
        f"  - {{gate: {name}, walks: ran, at: '2026-12-08T10:00:00Z', pr: 5}}\n"
    )
    return parse(text).passes[0].gate


def _read_tracker_marker(name: str) -> tuple[str, int] | None:
    from fr.gatebackfill.trackers import fr_gate_marker

    return fr_gate_marker(f"body\n<!-- fr-gate:{name} pr:41 -->\n<!-- fr-owed:plan:x#p3 -->\n")


def _read_gate_pass_marker(name: str) -> str | None:
    from fr.verification.labels import parse_gate_pass

    found = parse_gate_pass(f"<!-- fr:gate-pass {name} -->\nThe gate passed")
    return found.gate if found is not None else None


_STUBBED = "1. [ops-post] (op: step-1) converge with `make up`"


@pytest.mark.parametrize(
    ("carrier", "read", "expected"),
    [
        ("spec gate line", lambda: _read_spec_gate(_spec_section(f"gate: {_OLD}")), "ops-post"),
        (
            "spec row gate line",
            lambda: _read_spec_row_gate(_spec_section(f"gate: r1={_OLD}@prod")),
            "ops-post@prod",
        ),
        ("test plan tag", lambda: _read_step_tag(f"[{_OLD}] x"), "ops-post"),
        ("test plan env tag", lambda: _read_step_tag(f"[{_OLD}@prod] x"), "ops-post@prod"),
        ("journal gate token", lambda: _read_journal_token(_OLD), "ops-post"),
        ("exit baseline", lambda: _read_baseline(_OLD), ("ops-post", "ops-post")),
        ("strategy manifest", lambda: _read_strategy(_OLD), "ops-post"),
        ("triage remap", lambda: _read_remap(_OLD), "ops-post"),
        ("facts config", lambda: _read_facts_config(_OLD), "ops-post"),
        ("ops stub lead", lambda: _read_stub_lead(_OLD), _STUBBED),
        ("gate-backfill plan", lambda: _read_backfill_plan(f"{_OLD}@prod"), "ops-post@prod"),
        ("gate-pass record", lambda: _read_gate_pass_record(_OLD), "ops-post"),
        ("tracker marker", lambda: _read_tracker_marker(_OLD), ("ops-post", 41)),
        ("gate-pass marker", lambda: _read_gate_pass_marker(_OLD), "ops-post"),
    ],
)
def test_every_carrier_reads_the_old_name_as_the_new(
    carrier: str, read: Any, expected: object
) -> None:
    assert read() == expected, carrier


def test_the_new_names_read_as_themselves() -> None:
    assert _read_step_tag("[ops-post@prod] x") == "ops-post@prod"
    assert _read_strategy("ops-post") == "ops-post"
    assert _read_gate_pass_marker("ops-post@prod") == "ops-post@prod"


def test_read_old_gate_is_the_one_reader() -> None:
    from fr.gates import read_old_gate

    assert read_old_gate(_OLD) == "ops-post"
    assert read_old_gate(f"{_OLD}@prod") == "ops-post@prod"
    for name in ("tester", "tester@prod", "ops-pre", "ops-post", "owner", "none", "x"):
        assert read_old_gate(name) == name


class TestOldLabels:
    """`gate:devops` is `ops-post`; on an open PR also `ops-pre` exactly when its plan has a
    pre-merge op or cannot be read (the reader's default fails closed)."""

    def test_an_old_hold_is_ops_post_held(self) -> None:
        from fr.labels import gate_held, held_gates

        assert held_gates([f"gate:{_OLD}"]) == {"ops-post"}
        assert held_gates([f"gate:{_OLD}@prod"]) == {"ops-post@prod"}
        assert gate_held([f"gate:{_OLD}"])

    def test_an_old_hold_is_ops_pre_only_while_the_plan_says_so(self) -> None:
        from fr.labels import pre_merge_held

        assert pre_merge_held([f"gate:{_OLD}"]) == {"ops-pre"}
        assert pre_merge_held([f"gate:{_OLD}"], old_pre=True) == {"ops-pre"}
        assert pre_merge_held([f"gate:{_OLD}"], old_pre=False) == frozenset()
        # an env instance was never pre-merge: a pre-merge op takes no env
        assert pre_merge_held([f"gate:{_OLD}@prod"]) == frozenset()

    @pytest.mark.parametrize("spelled", ["DevOps", "DEVOPS"])
    def test_an_old_hold_in_any_case_holds_the_merge(self, spelled: str) -> None:
        """GitHub compares label names without case: `gate:DevOps` is the old hold too."""
        from fr.labels import gate_held, pre_merge_held

        assert pre_merge_held([f"gate:{spelled}"]) == {"ops-pre"}
        assert pre_merge_held([f"gate:{spelled}"], old_pre=False) == frozenset()
        assert gate_held([f"gate:{spelled}"])

    def test_old_passed_labels_pass_the_matching_ops_post_instance(self) -> None:
        from fr.labels import gate_held, held_gates, passed_gates, pre_merge_held

        labels = [f"gate:{_OLD}", f"gate:{_OLD}-passed", f"gate:{_OLD}@prod-passed"]
        assert passed_gates(labels) == {"ops-post", "ops-post@prod"}
        assert held_gates(labels) == frozenset()
        assert not gate_held(labels)
        # an old pass passes ops-post alone (R29b): before the merge the old hold still
        # holds ops-pre unless the plan has no pre-merge op
        assert pre_merge_held(labels) == {"ops-pre"}
        assert pre_merge_held(labels, old_pre=False) == frozenset()

    @pytest.mark.parametrize("spelled", [_OLD, "DevOps", "DEVOPS"])
    def test_an_old_passed_label_never_passes_ops_pre(self, spelled: str) -> None:
        """p1-r3: `gate:ops-pre-passed` counts only as R29c writes it; an old `-passed`
        label, in any case, passes no ops-pre, and one in other capitals passes nothing."""
        from fr.labels import passed_gates, pre_merge_held, pre_merge_passed

        labels = ["gate:ops-pre", f"gate:{spelled}-passed"]
        assert pre_merge_held(labels) == {"ops-pre"}
        assert pre_merge_passed(labels) == frozenset()
        if spelled != _OLD:
            assert passed_gates([f"gate:{spelled}-passed"]) == frozenset()

    def test_an_old_hold_and_a_new_pass_cancel(self) -> None:
        from fr.labels import gate_held, held_gates

        labels = [f"gate:{_OLD}", "gate:ops-post-passed"]
        assert held_gates(labels) == frozenset()
        assert not gate_held(labels)
        labels = [f"gate:{_OLD}@prod", "gate:ops-post@prod-passed"]
        assert held_gates(labels) == frozenset()

    def test_ops_pre_holds_the_merge_and_not_the_close_out(self) -> None:
        from fr.labels import gate_held, pre_merge_held

        assert pre_merge_held(["gate:ops-pre"]) == {"ops-pre"}
        assert pre_merge_held(["gate:ops-pre", "gate:ops-pre-passed"]) == frozenset()
        assert not gate_held(["gate:ops-pre"])


def test_a_host_gate_state_written_before_the_upgrade_reads_under_the_new_names(
    tmp_path: Any,
) -> None:
    import json

    from fr.ops.gate import HostGateState

    path = tmp_path / "state.json"
    path.write_text(
        json.dumps(
            {
                "stages": [1, 2],
                "stages_by_instance": {f"{_OLD}@prod": [4, 5], "tester@prod": [7]},
                "forgotten_by_instance": {"*": [], f"{_OLD}@prod": [6]},
            }
        )
    )
    state = HostGateState(path)
    assert state.stages("ops-post@prod") == {4, 5}
    assert state.stages("tester@prod") == {7}
    assert 6 in state.forgotten("ops-post@prod")
    state.mark(6, instance="ops-post@prod")
    assert state.stages("ops-post@prod") == {4, 5, 6}
    assert 6 not in state.forgotten("ops-post@prod")


# --- nothing writes the old name -------------------------------------------------------


def test_desired_labels_write_only_new_names() -> None:
    from fr.verification.labels import desired_labels

    names = [d.name for d in desired_labels(frozenset(), frozenset({"ops-pre", "ops-post@prod"}))]
    assert names == ["gate:ops-post@prod", "gate:ops-pre"]


def test_a_gate_pass_given_the_old_name_writes_the_new() -> None:
    from fr.verification.labels import pass_gate

    class Client:
        def __init__(self) -> None:
            self.comments: list[str] = []
            self.edits: list[tuple[frozenset[str], frozenset[str]]] = []

        def comment_pr(self, repo: str, pr: int, body: str) -> None:
            self.comments.append(body)

        def ensure_labels(self, repo: str, labels: object) -> None:
            pass

        def pr_comments(self, repo: str, pr: int) -> list[object]:
            return []

        def edit_pr_labels(
            self, repo: str, pr: int, *, add: frozenset[str], remove: frozenset[str]
        ) -> None:
            self.edits.append((add, remove))

    client = Client()
    pass_gate(client, "o/r", 5, _OLD, why="done", comment=False, labels=[f"gate:{_OLD}"])  # type: ignore[arg-type]
    assert client.edits == [(frozenset({"gate:ops-post-passed"}), frozenset({"gate:ops-post"}))]


def test_the_ops_stub_writes_no_old_name() -> None:
    from fr.ops.stub import propose

    spec = "# X\n\n## Test Plan\n\n1. [ops-post] converge with `make up`\n\n## After\n"
    ops, edits = propose(spec, set(), {"ops-post"})
    assert ops and edits
    assert _OLD not in repr(ops) + repr(edits)


def test_the_journal_writer_writes_the_new_name() -> None:
    from fr.journal.model import serialize_entry

    assert "gate=ops-post" in serialize_entry(_decision(gate=_OLD))


# --- ops-pre comes from the ops alone ---------------------------------------------------


def test_ops_pre_on_a_spec_gate_line_is_refused_naming_the_op_phase() -> None:
    from fr.verification.spec_section import SectionError, parse_section

    for line in ("gate: ops-pre", "gate: r1=ops-pre"):
        with pytest.raises(SectionError, match="phase: pre-merge"):
            parse_section(_spec_section(line))


def test_ops_pre_in_a_triage_exit_remap_is_refused_naming_the_op_phase() -> None:
    """p1-r2: `ops-pre` is never written as a gate by hand, in a triage `exit:` remap either
    (R29b), and the refusal says what a spec line's does."""
    import pydantic
    from fr.triage.model import ExitBlock

    with pytest.raises(pydantic.ValidationError, match="phase: pre-merge"):
        ExitBlock.model_validate({"gates": {"live": "ops-pre"}})
    assert ExitBlock.model_validate({"gates": {"live": "ops-post"}}).gates == {"live": "ops-post"}


# --- the source tripwire ----------------------------------------------------------------


def test_no_site_figure_draws_the_old_gate() -> None:
    """p1-r1: a figure is drawn, not read through `read_old_gate`, so one naming the old gate
    shows a label fr no longer writes."""
    from pathlib import Path

    figures = Path(__file__).parents[2] / "scripts" / "site" / "figures"
    found = [f.name for f in sorted(figures.glob("*.svg")) if _OLD in f.read_text().lower()]
    assert found == [], found


_LANE_MODULES = frozenset(
    {
        "fr/triage/lanes.py",
        "fr/triage/waits.py",
        "fr/triage/kanban.py",
        "fr/triage/views.py",
        "fr/triage/model.py",
        "fr/commands/triage_kanban_cmd.py",
    }
)
"""Modules where `needs-devops` is a lane: the board's vocabulary, which R29b does not
rename."""
_STAGE_PHRASES = ("DevOps stage", "DevOps barrier", "awaiting DevOps", "Needs you · DevOps")
"""The stage, its barrier and its board column, spelled exactly so: names of a stage of
work and a role, never a gate (p1-r6)."""


def _role_constants(tree: object) -> set[int]:
    """The ids of the string constants that spell the role (p1-r6): an item of `Role =
    Literal[...]`, or of a tuple assigned to `lanes`. Nowhere else."""
    import ast

    assert isinstance(tree, ast.AST)
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            target, value = node.target, node.value
        else:
            continue
        if not isinstance(target, ast.Name):
            continue
        literal = (
            target.id == "Role"
            and isinstance(value, ast.Subscript)
            and isinstance(value.value, ast.Name)
            and value.value.id == "Literal"
        )
        if literal or (target.id == "lanes" and isinstance(value, ast.Tuple)):
            out |= {id(c) for c in ast.walk(value) if isinstance(c, ast.Constant)}
    return out


def _old_name_literals(source: str, rel: str) -> list[str]:
    """Each string constant of *source* (docstrings aside) that names the old gate, in any
    case (GitHub compares labels without case), by line. Allowed by rule: the skill name
    `fr-devops-gate`, the stage phrases, in a lane module the lane name, and the role
    spelled as `Role`'s literal or a `lanes` tuple."""
    import ast

    tree = ast.parse(source)
    docs: set[int] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            docs.add(id(node.value))
    roles = _role_constants(tree)
    found: list[str] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        if id(node) in docs or id(node) in roles:
            continue
        text = node.value.replace(f"fr-{_OLD}-gate", "")
        for phrase in _STAGE_PHRASES:
            text = text.replace(phrase, "")
        if rel in _LANE_MODULES:
            text = text.replace(f"needs-{_OLD}", "")
        if re.search(rf"\b{_OLD}\b", text, re.IGNORECASE):
            found.append(f"{rel}:{node.lineno}: {node.value[:80]!r}")
    return found


def _scan(packages: Any) -> list[str]:
    """Every source file of every `packages/*/src`, but `fr.gates` (`read_old_gate` and its
    table): what the tripwire reads, keyed `<top package>/<path>`."""
    found: list[str] = []
    for src in sorted(packages.glob("*/src")):
        for path in sorted(src.rglob("*.py")):
            rel = path.relative_to(src).as_posix()
            if rel == "fr/gates.py":
                continue
            found += _old_name_literals(path.read_text(), rel)
    return found


def test_no_source_names_the_old_gate_outside_its_one_reader() -> None:
    from pathlib import Path

    assert _scan(Path(__file__).parents[2] / "packages") == []


def test_the_tripwire_finds_a_planted_literal() -> None:
    planted = f'GATE = "{_OLD}"\nSKILL = "fr-{_OLD}-gate"\nX = f"{{a}}@{_OLD}"\n'
    assert len(_old_name_literals(planted, "x.py")) == 2
    assert _old_name_literals(f'LANE = "needs-{_OLD}"\n', "fr/triage/lanes.py") == []
    # a gate comparison in a lane module is still a gate
    assert len(_old_name_literals(f'X = i.gate != "{_OLD}"\n', "fr/triage/lanes.py")) == 1


@pytest.mark.parametrize("spelled", ["DevOps", "DEVOPS", "Devops"])
def test_the_tripwire_matches_the_old_name_in_any_case(spelled: str) -> None:
    """p1-r6: a label is compared without case, so `gate:DevOps` is the old name too."""
    assert len(_old_name_literals(f'X = "gate:{spelled}"\n', "x.py")) == 1
    assert _old_name_literals('X = "the DevOps stage of run "\n', "x.py") == []


def test_the_tripwire_allows_the_role_only_as_its_literal_or_a_lanes_tuple() -> None:
    """p1-r6: in the role modules too, a bare old name is a finding unless it is an item of
    `Role = Literal[...]` or of a `lanes` tuple."""
    rel = "fr/triage/waits.py"
    assert _old_name_literals(f'Role = Literal["tester", "{_OLD}"]\n', rel) == []
    assert _old_name_literals(f'lanes = ("tester", "{_OLD}")\n', "fr/triage/model.py") == []
    assert len(_old_name_literals(f'X = "{_OLD}"\n', rel)) == 1
    assert len(_old_name_literals(f'R = {{"needs-{_OLD}": "{_OLD}"}}\n', rel)) == 1
    assert len(_old_name_literals(f'if role == "{_OLD}": pass\n', "fr/triage/model.py")) == 1


def test_the_tripwire_scans_every_package(tmp_path: Any) -> None:
    """p1-r6: every `packages/*/src`, not only fr's."""
    for top, pkg in (("fr", "fr"), ("fr-herdr", "fr_herdr"), ("fr-dispatch", "fr_dispatch")):
        mod = tmp_path / top / "src" / pkg / "x.py"
        mod.parent.mkdir(parents=True)
        mod.write_text(f'GATE = "gate:{_OLD}"\n')
    found = _scan(tmp_path)
    assert {f.split("/")[0] for f in found} == {"fr", "fr_herdr", "fr_dispatch"}
