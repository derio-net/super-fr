"""Tests for `vk.plan_ops.set_tracking_issue`.

Each test copies the minimal v2 plan fixture into a tmp_path under a
git repo and exercises the writer. The helper must:

  - write the URL into <plan_dir>/<NN>.yaml,
  - stage the file via `git add`,
  - be idempotent on a same-url re-call (no file rewrite),
  - overwrite a different existing URL silently,
  - raise `PlanEditError` if the phase yaml is missing,
  - re-parse after the write and translate any `PlanSchemaError` into a
    `PlanEditError`,
  - behave identically for `tag: manual` phases.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from fr.version_floor import CEILING_VERSION

FIXTURE = Path(__file__).parent / "fixtures" / "v2_plan_minimal"


def _setup_plan(tmp_path: Path) -> Path:
    """Copy the minimal fixture into a fresh git repo under tmp_path.

    Returns the plan dir (`tmp_path / "docs/superpowers/plans/v2_plan_minimal"`).
    """
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "test@example.com"],
        check=True,
    )
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Test"], check=True)
    plan_dir = tmp_path / "docs" / "superpowers" / "plans" / "v2_plan_minimal"
    plan_dir.parent.mkdir(parents=True)
    shutil.copytree(FIXTURE, plan_dir)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-q", "-m", "init"], check=True)
    return plan_dir


def _staged_files(repo_root: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "diff", "--cached", "--name-only"],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout


URL = "https://github.com/derio-net/test/issues/42"
URL_B = "https://github.com/derio-net/test/issues/99"


def test_set_tracking_issue_writes_url_and_stages(tmp_path):
    from fr import plan_ops

    plan_dir = _setup_plan(tmp_path)

    plan_ops.set_tracking_issue(plan_dir, 1, URL)

    raw = yaml.safe_load((plan_dir / "01.yaml").read_text())
    assert raw["phase"]["tracking_issue"] == URL

    staged = _staged_files(tmp_path)
    # Relative path from repo_root to 01.yaml
    rel = (plan_dir / "01.yaml").relative_to(tmp_path)
    assert str(rel) in staged


def test_set_tracking_issue_idempotent_on_same_url(tmp_path):
    from fr import plan_ops

    plan_dir = _setup_plan(tmp_path)
    plan_ops.set_tracking_issue(plan_dir, 1, URL)

    phase_path = plan_dir / "01.yaml"
    before = phase_path.read_bytes()

    plan_ops.set_tracking_issue(plan_dir, 1, URL)  # second call

    after = phase_path.read_bytes()
    assert before == after


def test_set_tracking_issue_overwrites_different_non_null_url(tmp_path):
    from fr import plan_ops

    plan_dir = _setup_plan(tmp_path)
    plan_ops.set_tracking_issue(plan_dir, 1, URL)

    # Replacement: no exception, yaml carries URL_B
    plan_ops.set_tracking_issue(plan_dir, 1, URL_B)

    raw = yaml.safe_load((plan_dir / "01.yaml").read_text())
    assert raw["phase"]["tracking_issue"] == URL_B


def test_set_tracking_issue_raises_when_phase_yaml_missing(tmp_path):
    from fr import plan_ops
    from fr.plan_ops import PlanEditError

    plan_dir = _setup_plan(tmp_path)

    with pytest.raises(PlanEditError) as ei:
        plan_ops.set_tracking_issue(plan_dir, 99, URL)

    msg = str(ei.value)
    assert "99" in msg
    assert "99.yaml" in msg


def test_set_tracking_issue_works_for_manual_phase(tmp_path):
    from fr import plan_ops

    plan_dir = _setup_plan(tmp_path)

    # Flip the fixture's phase to tag: manual before the call
    phase_path = plan_dir / "01.yaml"
    raw = yaml.safe_load(phase_path.read_text())
    raw["phase"]["tag"] = "manual"
    phase_path.write_text(yaml.safe_dump(raw, sort_keys=False))
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-q", "-m", "flip"], check=True)

    plan_ops.set_tracking_issue(plan_dir, 1, URL)

    raw_after = yaml.safe_load(phase_path.read_text())
    assert raw_after["phase"]["tracking_issue"] == URL
    assert raw_after["phase"]["tag"] == "manual"

    staged = _staged_files(tmp_path)
    rel = phase_path.relative_to(tmp_path)
    assert str(rel) in staged


def test_set_tracking_issue_raises_on_post_write_schema_invalid(tmp_path):
    """If the post-write re-parse fails schema validation, the writer must
    translate the PlanSchemaError into a PlanEditError so callers see a
    single exception type from the writer surface.
    """
    from fr import plan_ops
    from fr.parser import PlanSchemaError
    from fr.plan_ops import PlanEditError

    plan_dir = _setup_plan(tmp_path)

    # Pre-write parse must succeed; post-write parse must raise. side_effect
    # consumed once for the pre-write call, once for the post-write call.
    real_parse = plan_ops.parse

    def fake_parse(dir_: Path):
        if not fake_parse.called:  # type: ignore[attr-defined]
            fake_parse.called = True  # type: ignore[attr-defined]
            return real_parse(dir_)
        raise PlanSchemaError("synthetic post-write schema failure")

    fake_parse.called = False  # type: ignore[attr-defined]

    with patch.object(plan_ops, "parse", side_effect=fake_parse):
        with pytest.raises(PlanEditError) as ei:
            plan_ops.set_tracking_issue(plan_dir, 1, URL)

    assert "schema" in str(ei.value).lower() or "synthetic" in str(ei.value)


# ---------------------------------------------------------------------------
# self_review — the trailing-manual invariant (#496, spec 3.D.1)
#
# "No manual phase may be outstanding when an agentic phase after it runs."
# These plans are built INLINE rather than copied from a fixture folder,
# because the shapes under test (a middle manual phase, an agentic phase
# depending on a manual one) are shapes no fixture has — spec 1.4 measured
# the whole on-disk corpus as already compliant.


def _review_repo(tmp_path: Path) -> Path:
    """A minimal git repo with a docs/superpowers/ tree."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "test@example.com"],
        check=True,
    )
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Test"], check=True)
    (tmp_path / "docs" / "superpowers" / "specs").mkdir(parents=True)
    (tmp_path / "docs" / "superpowers" / "plans").mkdir()
    return tmp_path


def _shaped_plan(tmp_path: Path, shapes: list[tuple[int, str, tuple[int, ...]]]) -> Path:
    """Scaffold a plan whose phases are exactly `shapes`.

    Each shape is `(number, tag, depends_on)`; every phase gets one task
    with one step, so `plan_locally_complete` is decided purely by whether
    the test ticks it.
    """
    from fr.plan_ops import PhaseSpec, create

    repo = _review_repo(tmp_path)
    spec_path = repo / "docs" / "superpowers" / "specs" / "2026-09-20-shape.md"
    spec_path.write_text(
        "# Shape spec\n\n"
        "## Implementation Plans\n\n"
        "| Plan | Repo | File | Depends on |\n"
        "|------|------|------|------------|\n"
    )
    create(
        repo_root=repo,
        slug="2026-09-20-shape",
        spec=str(spec_path.relative_to(repo)),
        target_repo="derio-net/test",
        fr_version=f">=3.0.0,<{CEILING_VERSION}",
        phases=[
            PhaseSpec(
                number=n,
                title=f"Phase {n}",
                tag=tag,  # type: ignore[arg-type]
                depends_on=deps,
                tasks=(
                    {
                        "number": 1,
                        "title": "t",
                        "steps": [{"id": f"P{n}.T1.S1", "text": "do the thing"}],
                    },
                ),
            )
            for n, tag, deps in shapes
        ],
        prose="# x\n",
    )
    return repo / "docs" / "superpowers" / "plans" / "2026-09-20-shape"


def _placement_issues(plan_dir: Path) -> list:
    """Only the issues this rule raises — both messages quote `tag: manual`."""
    from fr import parse
    from fr.plan_ops import self_review

    return [i for i in self_review(parse(plan_dir)) if "`tag: manual`" in i.message]


def test_self_review_errors_on_a_manual_phase_before_an_agentic_one(tmp_path):
    """1 agentic, 2 manual (unticked), 3 agentic — phase 3 would wait on a human."""
    plan_dir = _shaped_plan(
        tmp_path,
        [(1, "agentic", ()), (2, "manual", ()), (3, "agentic", ())],
    )

    issues = _placement_issues(plan_dir)

    assert len(issues) == 1, [str(i) for i in issues]
    assert issues[0].severity == "error"
    assert "phase 2" in issues[0].message
    assert "3" in issues[0].message


def test_self_review_accepts_a_back_loaded_manual_phase(tmp_path):
    """1,2,3 agentic + 4 manual — fr-goal 3's default disposition."""
    plan_dir = _shaped_plan(
        tmp_path,
        [(1, "agentic", ()), (2, "agentic", ()), (3, "agentic", ()), (4, "manual", ())],
    )

    assert _placement_issues(plan_dir) == []


def test_self_review_accepts_a_trailing_manual_block(tmp_path):
    """1,2 agentic + 3,4 manual — a trailing BLOCK, not just one phase."""
    plan_dir = _shaped_plan(
        tmp_path,
        [(1, "agentic", ()), (2, "agentic", ()), (3, "manual", ()), (4, "manual", ())],
    )

    assert _placement_issues(plan_dir) == []


def test_self_review_accepts_a_front_loaded_manual_phase_once_ticked(tmp_path):
    """1 manual (all steps ticked) + 2,3 agentic — the operator's go is given.

    The 'or already complete' clause is load-bearing, not a softening: it
    is what keeps fr-goal 3's front-load exception expressible.
    """
    from tests.plan_state import tick

    plan_dir = _shaped_plan(
        tmp_path,
        [(1, "manual", ()), (2, "agentic", ()), (3, "agentic", ())],
    )
    assert _placement_issues(plan_dir), "unticked front-load must error first"

    tick(plan_dir, "P1.T1.S1")

    assert _placement_issues(plan_dir) == []


def test_the_canonical_front_load_shape_survives_its_own_dependency(tmp_path):
    """Review `r4-f1`. fr-goal §3 front-loads a manual phase "only when
    agentic work depends on it" — so the dependency IS the definition of
    front-loading, and the canonical shape is `1 [manual] (ticked, the
    operator\'s go), 2 agentic depends_on [1]`.

    An earlier draft made the dependency half unconditional over every manual
    phase, which looks stricter and therefore safer. It is not: it errors on
    this shape forever, with no remedy that keeps the plan\'s meaning —
    dropping the dependency discards a true fact about build order, and
    making phase 2 manual abandons the automation. Both halves of the rule
    key on *outstanding*, which is what operator decision `d5` chose.
    """
    from tests.plan_state import tick

    plan_dir = _shaped_plan(
        tmp_path,
        [(1, "manual", ()), (2, "agentic", (1,)), (3, "agentic", (2,))],
    )
    # Unticked, this is the hazard and must error: phase 2 waits on a human.
    before = _placement_issues(plan_dir)
    assert before, "an OUTSTANDING front-loaded dependency must still error"
    assert any("depends_on phase 1" in i.message for i in before), [str(i) for i in before]

    tick(plan_dir, "P1.T1.S1")  # the operator does the work and gives the go

    assert _placement_issues(plan_dir) == []


def test_a_dependency_on_an_outstanding_trailing_manual_phase_still_errors(tmp_path):
    """The other side of `r4-f1`: relaxing the dependency half to *outstanding*
    must not relax it to nothing. A trailing manual phase is legal by
    position, and an agentic phase waiting on it while it is unticked is
    exactly the hazard position alone cannot see."""
    plan_dir = _shaped_plan(
        tmp_path,
        [(1, "agentic", ()), (2, "agentic", (4,)), (3, "agentic", ()), (4, "manual", ())],
    )

    issues = _placement_issues(plan_dir)

    assert len(issues) == 1, [str(i) for i in issues]
    assert issues[0].severity == "error"
    assert "still outstanding" in issues[0].message


def test_trailing_manual_block_is_the_maximal_suffix(tmp_path):
    """Phase 5's preflight imports this, so its semantics are pinned here.

    `1 agentic, 2 manual, 3 agentic, 4 manual` has trailing block {4} —
    phase 2 is a manual phase that is NOT trailing, which is the whole
    shape the rule exists to reject.
    """
    from fr import parse
    from fr.plan_ops import _trailing_manual_block

    plan_dir = _shaped_plan(
        tmp_path,
        [(1, "agentic", ()), (2, "manual", ()), (3, "agentic", ()), (4, "manual", ())],
    )

    assert _trailing_manual_block(parse(plan_dir)) == {4}


def test_trailing_manual_block_is_empty_when_no_phase_is_manual(tmp_path):
    from fr import parse
    from fr.plan_ops import _trailing_manual_block

    plan_dir = _shaped_plan(tmp_path, [(1, "agentic", ()), (2, "agentic", ())])

    assert _trailing_manual_block(parse(plan_dir)) == set()


def test_trailing_manual_block_covers_an_all_manual_plan(tmp_path):
    from fr import parse
    from fr.plan_ops import _trailing_manual_block

    plan_dir = _shaped_plan(tmp_path, [(1, "manual", ()), (2, "manual", ())])

    assert _trailing_manual_block(parse(plan_dir)) == {1, 2}


def test_self_review_errors_when_an_agentic_phase_depends_on_a_manual_one(tmp_path):
    """Position alone is not the invariant (spec 3.D.1).

    1,2,3 agentic + 4 trailing manual is a VALID *shape*, so the position
    rule is silent — but phase 2 declaring `depends_on: [4]` reintroduces
    the hazard by other means: phase 2 cannot start until a human acts.
    """
    plan_dir = _shaped_plan(
        tmp_path,
        [(1, "agentic", ()), (2, "agentic", (4,)), (3, "agentic", ()), (4, "manual", ())],
    )

    issues = _placement_issues(plan_dir)

    assert len(issues) == 1, [str(i) for i in issues]
    assert issues[0].severity == "error"
    assert "phase 2" in issues[0].message
    assert "4" in issues[0].message


def test_self_review_allows_a_manual_phase_depending_on_an_agentic_one(tmp_path):
    """The other direction stays legal: a trailing manual phase may declare
    backward deps on the agentic work it collects."""
    plan_dir = _shaped_plan(
        tmp_path,
        [(1, "agentic", ()), (2, "agentic", ()), (3, "manual", (1, 2))],
    )

    assert _placement_issues(plan_dir) == []


# ---------------------------------------------------------------------------
# create() installs the plan-validator wrapper when it is missing
# (2026-09-25 fr-goal-closeout-defects spec §3.B)


def _bare_repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "config", "user.email", "test@example.com"], check=True
    )
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Test"], check=True)
    (tmp_path / "docs" / "superpowers" / "specs").mkdir(parents=True)
    (tmp_path / "docs" / "superpowers" / "plans").mkdir()
    return tmp_path


def _create_args(repo: Path, slug: str) -> dict:
    from fr.plan_ops import PhaseSpec

    return dict(
        repo_root=repo,
        slug=slug,
        spec=None,
        target_repo="derio-net/test",
        fr_version=f">=1.0.0,<{CEILING_VERSION}",
        phases=[PhaseSpec(number=1, title="t", tasks=())],
        prose="# x\n",
    )


def test_create_installs_missing_wrapper_and_stages_it(tmp_path):
    from fr import plan_ops
    from fr.plan_validator_wrapper import is_super_fr_validator_wrapper

    repo = _bare_repo(tmp_path)

    plan_ops.create(**_create_args(repo, "2026-05-10-no-wrapper"))

    wrapper = repo / "scripts" / "validate-plans.sh"
    assert wrapper.is_file()
    assert wrapper.stat().st_mode & 0o111
    assert is_super_fr_validator_wrapper(wrapper)

    staged = _staged_files(repo)
    assert "scripts/validate-plans.sh" in staged
    assert "docs/superpowers/plans/2026-05-10-no-wrapper/_meta.yaml" in staged


def test_create_with_foreign_wrapper_warns_and_leaves_it_byte_identical(tmp_path, caplog):
    from fr import plan_ops

    repo = _bare_repo(tmp_path)
    wrapper = repo / "scripts" / "validate-plans.sh"
    wrapper.parent.mkdir()
    foreign = "#!/usr/bin/env bash\n# our own house validator\nexit 0\n"
    wrapper.write_text(foreign)
    wrapper.chmod(0o755)

    with caplog.at_level("WARNING"):
        plan = plan_ops.create(**_create_args(repo, "2026-05-10-foreign-wrapper"))

    assert plan.meta.plan == "2026-05-10-foreign-wrapper"
    assert wrapper.read_text() == foreign
    assert any("validate-plans.sh" in r.message for r in caplog.records)


def test_create_with_existing_super_fr_wrapper_leaves_it_unchanged(tmp_path):
    from fr import plan_ops
    from fr.plan_validator_wrapper import WRAPPER_TEXT

    repo = _bare_repo(tmp_path)
    wrapper = repo / "scripts" / "validate-plans.sh"
    wrapper.parent.mkdir()
    wrapper.write_text(WRAPPER_TEXT)
    wrapper.chmod(0o755)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "wrapper"], check=True)
    before = wrapper.read_bytes()

    plan_ops.create(**_create_args(repo, "2026-05-10-existing-wrapper"))

    assert wrapper.read_bytes() == before
    staged = _staged_files(repo)
    assert "scripts/validate-plans.sh" not in staged


# --- canonical spec: form (2026-09-26 archive-repair-scope) ---


def _create_with_spec(repo: Path, spec: str | None) -> Path:
    from fr.plan_ops import PhaseSpec, create

    create(
        repo_root=repo,
        slug="2026-09-26-canon",
        spec=spec,
        target_repo="derio-net/test",
        fr_version=f">=3.0.0,<{CEILING_VERSION}",
        phases=[
            PhaseSpec(
                number=1,
                title="P",
                tag="agentic",  # type: ignore[arg-type]
                depends_on=(),
                tasks=({"number": 1, "title": "t", "steps": [{"id": "P1.T1.S1", "text": "x"}]},),
            )
        ],
        prose="p",
    )
    return repo / "docs/superpowers/plans/2026-09-26-canon/_meta.yaml"


def _spec_file(repo: Path, name: str = "x-design.md") -> Path:
    p = repo / "docs" / "superpowers" / "specs" / name
    p.write_text(
        "# X\n\n## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n|---|---|---|---|\n"
    )
    return p


def test_create_with_full_spec_path_writes_bare_filename_and_repair_is_a_no_op(tmp_path):
    from fr.repair import repair_repo

    repo = _review_repo(tmp_path)
    _spec_file(repo)
    meta = _create_with_spec(repo, "docs/superpowers/specs/x-design.md")
    assert "spec: x-design.md\n" in meta.read_text()
    assert repair_repo(repo, write=False).rewrites == []


def test_create_stores_unresolvable_spec_verbatim(tmp_path):
    repo = _review_repo(tmp_path)
    meta = _create_with_spec(repo, "docs/superpowers/specs/not-yet-design.md")
    assert "spec: docs/superpowers/specs/not-yet-design.md\n" in meta.read_text()


def test_create_does_not_shorten_a_same_named_file_elsewhere(tmp_path):
    repo = _review_repo(tmp_path)
    _spec_file(repo)
    (repo / "notes").mkdir()
    (repo / "notes" / "x-design.md").write_text(
        "# X\n\n## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n|---|---|---|---|\n"
    )
    meta = _create_with_spec(repo, "notes/x-design.md")
    assert "spec: notes/x-design.md\n" in meta.read_text()


def test_bare_spec_plan_parses_to_spec_path_before_and_after_archive(tmp_path):
    import shutil

    from fr.parser import parse

    repo = _review_repo(tmp_path)
    spec = _spec_file(repo)
    meta = _create_with_spec(repo, "docs/superpowers/specs/x-design.md")
    plan_dir = meta.parent
    assert parse(plan_dir).spec_path == "docs/superpowers/specs/x-design.md"
    (repo / "docs/superpowers/implemented/specs").mkdir(parents=True)
    shutil.move(str(spec), str(repo / "docs/superpowers/implemented/specs/x-design.md"))
    assert parse(plan_dir).spec_path == "docs/superpowers/implemented/specs/x-design.md"


# --- gh#502: a writer rewrites the block it changes, not the whole file -----

_HAND_STYLED_TASKS = (
    "# a hand-written comment the dumper would drop\n"
    "tasks:\n"
    "  - number: 1\n"
    "    title: 'Fixture task'\n"
    "    steps:\n"
    "      - id: P1.T1.S1\n"
    '        text: "Fixture step,\\n  double-quoted the way safe_dump writes it"\n'
)


def _hand_styled(plan_dir: Path) -> tuple[Path, str, str]:
    """Restyle the fixture's `tasks:` block the way a hand edit leaves it.
    Returns the phase path and the text before / after the `state:` block."""
    phase = plan_dir / "01.yaml"
    text = phase.read_text()
    head, _, rest = text.partition("tasks:\n")
    _, _, state = rest.partition("state:\n")
    phase.write_text(head + _HAND_STYLED_TASKS + "state:\n" + state)
    new = phase.read_text()
    return phase, new[: new.index("state:\n")], new[new.index("state:\n") :]


def test_a_tick_leaves_everything_outside_the_state_block_byte_identical(tmp_path):
    from tests.plan_state import tick

    plan_dir = _setup_plan(tmp_path)
    phase, before_state, _ = _hand_styled(plan_dir)

    tick(plan_dir, "P1.T1.S1", note="done here")

    after = phase.read_text()
    assert after.startswith(before_state), "a tick re-serialised the hand-styled tasks block"
    assert yaml.safe_load(after)["state"]["steps"]["P1.T1.S1"]["state"] == "x"


def test_tracking_issue_rewrites_only_the_phase_block(tmp_path):
    from fr import plan_ops

    plan_dir = _setup_plan(tmp_path)
    phase, before_state, state_block = _hand_styled(plan_dir)

    plan_ops.set_tracking_issue(plan_dir, 1, URL)

    after = phase.read_text()
    assert _HAND_STYLED_TASKS in after
    assert after.endswith(state_block)
    assert yaml.safe_load(after)["phase"]["tracking_issue"] == URL


def test_complete_phase_leaves_everything_outside_the_state_block_byte_identical(tmp_path):
    from tests.plan_state import complete_phase, tick

    plan_dir = _setup_plan(tmp_path)
    tick(plan_dir, "P1.T1.S1")
    phase, before_state, _ = _hand_styled(plan_dir)

    complete_phase(plan_dir, 1)

    after = phase.read_text()
    assert after.startswith(before_state)
    assert yaml.safe_load(after)["state"]["completion"]["at"] is not None


def test_a_flow_style_state_block_is_replaced_whole_and_still_ticks(tmp_path):
    """A one-line flow-style `state:` the dumper would never write: the block
    ends at the next top-level key, so it is replaced whole and the file still
    parses to exactly the intended document."""
    from tests.plan_state import tick

    plan_dir = _setup_plan(tmp_path)
    phase = plan_dir / "01.yaml"
    text = phase.read_text()
    head = text[: text.index("state:\n")]
    phase.write_text(
        head + "state: {steps: {P1.T1.S1: {state: ' ', ticked_at: null, note: null}},"
        " completion: {at: null, note: null, observed_prs: []}}\n"
    )

    tick(plan_dir, "P1.T1.S1")

    raw = yaml.safe_load(phase.read_text())
    assert raw["state"]["steps"]["P1.T1.S1"]["state"] == "x"
    assert raw["tasks"][0]["steps"][0]["id"] == "P1.T1.S1"


def test_an_alias_into_the_replaced_block_falls_back_instead_of_raising(tmp_path):
    """Review low (gh#502): an anchor inside `state:` that a later key aliases
    is dropped by the splice; the check must fall back, not raise."""
    from fr.plan_ops import rewrite_phase_text

    original = "state:\n  steps: &s\n    a: 1\nlater: *s\n"
    raw = yaml.safe_load(original)
    raw["state"]["steps"]["a"] = 2

    out = rewrite_phase_text(original, raw, "state")

    assert yaml.safe_load(out) == raw


# --- the ops gap and op pointers (spec 2026-11-01-ops-gate-probes R3, R7) ---------------

_GATED = "\n## Verification\n\nstrategy: none\ngate: devops\n\n## Test Plan\n\n"


def _gated_plan(tmp_path, monkeypatch, *steps: str, ops_yaml: str | None = None):
    from fr.parser import parse as parse_plan

    from tests.unit.test_ops_artifacts import _plan

    plan_dir = _plan(tmp_path, monkeypatch)
    spec = tmp_path / "docs/superpowers/specs/2026-10-22-toy.md"
    spec.write_text(spec.read_text() + _GATED + "\n".join(steps) + "\n")
    from tests.unit.acceptance_helpers import write_fragments

    # names the repo: no origin here
    write_fragments(tmp_path, [], repo="derio-net/own", feature="legacy")
    if ops_yaml is not None:
        (plan_dir / "ops.yaml").write_text(ops_yaml)
    return parse_plan(plan_dir)


def _ops_issues(plan):
    from fr.plan_ops import self_review

    return [
        i
        for i in self_review(plan)
        if "ops gap" in i.message or "(op:" in i.message or "TODO" in i.message
    ]


_OP = "schema_version: 2\nops:\n  - {id: a, summary: s, phase: post-merge, check: CHECK}\n"


def test_self_review_warns_of_an_ops_gap(tmp_path, monkeypatch):
    plan = _gated_plan(tmp_path, monkeypatch, "- run `pulumi up` on the stack", "- walk it")
    (issue,) = _ops_issues(plan)
    assert issue.severity == "warn"
    assert "step 1" in issue.message and "pulumi up" in issue.message
    assert "fr ops stub" in issue.message and "none:" in issue.message


def test_self_review_is_quiet_with_a_none_acknowledgement(tmp_path, monkeypatch):
    plan = _gated_plan(
        tmp_path, monkeypatch, "- run `pulumi up`", ops_yaml="schema_version: 2\nnone: by hand\n"
    )
    assert _ops_issues(plan) == []


def test_a_pointer_to_an_undeclared_op_is_an_error(tmp_path, monkeypatch):
    plan = _gated_plan(
        tmp_path,
        monkeypatch,
        "- (op: missing) run it",
        ops_yaml=_OP.replace("CHECK", "'true'"),
    )
    (issue,) = _ops_issues(plan)
    assert issue.severity == "error" and "missing" in issue.message


def test_an_op_whose_check_is_still_todo_is_an_error(tmp_path, monkeypatch):
    plan = _gated_plan(
        tmp_path, monkeypatch, "- (op: a) run it", ops_yaml=_OP.replace("CHECK", "TODO")
    )
    (issue,) = _ops_issues(plan)
    assert issue.severity == "error" and "`a`" in issue.message and "TODO" in issue.message


def test_an_unreadable_verification_section_skips_the_gap_warning(tmp_path, monkeypatch):
    plan = _gated_plan(tmp_path, monkeypatch, "- run `pulumi up`")
    spec = tmp_path / "docs/superpowers/specs/2026-10-22-toy.md"
    spec.write_text(spec.read_text().replace("gate: devops", "gate: devops\ngate: nonsense!"))
    from fr.verification.exit import exit_for_spec
    from fr.verification.spec_section import SectionError

    with pytest.raises(SectionError):
        exit_for_spec(tmp_path, "docs/superpowers/specs/2026-10-22-toy.md")
    assert [i for i in _ops_issues(plan) if "ops gap" in i.message] == []


def test_self_review_reports_the_todo_check_of_a_stubbed_plan(tmp_path, monkeypatch):
    from fr.ops.stub import append_ops, propose

    spec = "## Test Plan\n\n1. [devops] converge `pulumi up --yes`\n"
    ops, _ = propose(spec, set(), {"devops"})
    plan = _gated_plan(
        tmp_path, monkeypatch, "- (op: step-1) run it", ops_yaml=append_ops(None, ops)
    )
    (issue,) = _ops_issues(plan)
    assert issue.severity == "error" and "`step-1`" in issue.message and "TODO" in issue.message


# ---------------------------------------------------------------------------
# R6: a refused write leaves every phase file byte-identical, and git untouched


def _phase_bytes(plan_dir: Path) -> dict[str, object]:
    """Every file of the plan (phase files, `_meta.yaml`, the prose), plus the
    repository's HEAD and `git status --porcelain`: a refusal must leave no byte
    changed, nothing staged and no commit (review l-tests-r2)."""
    snap: dict[str, object] = {
        str(p.relative_to(plan_dir)): p.read_bytes()
        for p in sorted(plan_dir.rglob("*"))
        if p.is_file()
    }

    def git(*args: str, check: bool = True) -> str:
        return subprocess.run(
            ["git", "-C", str(plan_dir), *args], capture_output=True, text=True, check=check
        ).stdout

    snap["<HEAD>"] = git("rev-parse", "--verify", "-q", "HEAD", check=False)  # "" when unborn
    snap["<status>"] = git("status", "--porcelain", "--untracked-files=all")
    return snap


def test_a_tick_the_scratch_parse_refuses_leaves_every_phase_file_byte_identical(
    tmp_path, monkeypatch
):
    from fr import plan_ops
    from fr.record.apply import RecordRefusedError

    from tests.plan_state import tick

    plan_dir = _setup_plan(tmp_path)
    before = _phase_bytes(plan_dir)

    def _break_schema(original: str, raw: dict, *keys: str) -> str:
        broken = {k: v for k, v in raw.items() if k != "tasks"}
        return yaml.safe_dump(broken)

    monkeypatch.setattr(plan_ops, "rewrite_phase_text", _break_schema)

    with pytest.raises(RecordRefusedError, match="would leave the plan unparseable"):
        tick(plan_dir, "P1.T1.S1")

    assert _phase_bytes(plan_dir) == before


def test_a_completion_the_refactor_gate_refuses_leaves_every_phase_file_byte_identical(
    tmp_path,
):
    from fr.plan_ops import PhaseSpec, create
    from fr.record.apply import RecordRefusedError

    from tests.plan_state import complete_phase, tick

    repo = _review_repo(tmp_path)
    spec_path = repo / "docs" / "superpowers" / "specs" / "2026-09-20-gate.md"
    spec_path.write_text(
        "# Gate spec\n\n"
        "## Implementation Plans\n\n"
        "| Plan | Repo | File | Depends on |\n"
        "|------|------|------|------------|\n"
    )
    create(
        repo_root=repo,
        slug="2026-09-20-gate",
        spec=str(spec_path.relative_to(repo)),
        target_repo="derio-net/test",
        fr_version=f">=3.0.0,<{CEILING_VERSION}",
        phases=[
            PhaseSpec(
                number=1,
                title="Build",
                tasks=(
                    {
                        "number": 1,
                        "title": "t",
                        "steps": [
                            {"id": "P1.T1.S1", "text": "RED: add the test"},
                            {"id": "P1.T1.S2", "text": "GREEN: implement it"},
                        ],
                    },
                ),
            )
        ],
        prose="# x\n",
    )
    plan_dir = repo / "docs" / "superpowers" / "plans" / "2026-09-20-gate"
    tick(plan_dir, "P1.T1.S1")
    tick(plan_dir, "P1.T1.S2")
    before = _phase_bytes(plan_dir)

    with pytest.raises(RecordRefusedError, match="no refactor step and no refactor reason"):
        complete_phase(plan_dir, 1)

    assert _phase_bytes(plan_dir) == before
