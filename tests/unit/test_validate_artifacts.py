"""`fr validate artifacts` — every version ships a structure validator (spec §3.F).

Four properties, one per shape of failure the spec names:

1. a well-formed artifact of **every registered kind** passes;
2. a missing required field fails **naming the file and the field** — a
   validator that says "invalid" without saying where is a validator nobody
   uses;
3. an unreadable/unknown stamp fails, and a stamp **newer than this fr** fails
   closed with an upgrade message (spec §2 non-goals: no downgrades);
4. a **duplicated section block** in a spec is caught.

(4) is not hypothetical. Commit 7ece5a9 on this branch spliced a spec with
``end = text.index("## Implementation Plans")``, which matched an *inline
mention* of that heading sitting BEFORE the section being replaced; with
``end < start`` the tail was re-appended, duplicating ~640 lines and fusing a
heading mid-sentence. Nothing caught it — no test validates spec structure and
`fr acceptance check` only verifies that rows *cite* a spec. The two tests at
the bottom of this file reproduce that exact splice and assert both signals
fire.

The kind coverage is derived from `ARTIFACT_KINDS`, never from a hand-written
list: a sixth kind added to the registry with no validator must fail here, not
pass silently.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS, artifact_kind
from fr.artifacts.validate import validate_artifact, validate_repo
from fr.cli import app
from fr.record.model import RECORD_SCHEMA_VERSION
from typer.testing import CliRunner

pytestmark = pytest.mark.own_artifacts

runner_cli = CliRunner()

REPO_ROOT = Path(__file__).resolve().parents[2]


# --- fixtures: one well-formed artifact per kind --------------------------


def _w(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


PLAN_SLUG = "2019-03-04-thermosiphon-rebuild"

GOOD_META = f"""schema_version: 2
plan: 2019-03-04-thermosiphon-rebuild
spec: {ARTIFACT_ROOT}/specs/2019-03-04-thermosiphon-rebuild-design.md
target_repo: derio-net/super-fr
created: '2019-03-04'
"""

GOOD_PHASE = """schema_version: 2
phase:
  number: 1
  title: Phase 1
  tag: agentic
  depends_on: []
  tracking_issue: null
tasks:
  - number: 1
    title: Task
    steps:
      - id: P1.T1.S1
        text: Do the thing
state:
  steps:
    P1.T1.S1:
      state: " "
      ticked_at: null
      note: null
  completion:
    at: null
    note: null
    observed_prs: []
"""

GOOD_JOURNAL = f"""<!-- fr:journal-schema={ARTIFACT_KINDS["journal"].current_version} -->
# Journal

<!-- fr:journal kind=discovery scope=plan id=d-one created=2019-03-04T00:00:00 phase=1 -->
### d-one · discovery · A thing I found (phase 1)

Body.
"""

RUN_STAMP = f"schema_version: {ARTIFACT_KINDS['run'].current_version}\n"
"""Built from the registry, never typed. The `run` kind moved past version 1
when `StepRecord.answered_by` landed, and a fixture carrying a hand-written
stamp has to be found and edited again on the next bump — while reading as
"a well-formed run" until someone does."""

GOOD_RUN = (
    RUN_STAMP
    + """run: 2019-03-04-feat-widget
workflow: fr-goal@1
branch: feat/widget
started: '2019-03-04T00:00:00'
cursor: implement
steps:
  brainstorm:
    state: done
  implement:
    state: running
"""
)

GOOD_MATRIX = (
    f"schema_version: {ARTIFACT_KINDS['matrix'].current_version}\n"  # built, never typed
    + f"""org: derio-net
repo: super-fr
rows:
  - id: a-row
    capability: A capability
    acceptance: It works.
    origin:
      - super-fr:{ARTIFACT_ROOT}/specs/2019-03-04-thermosiphon-rebuild-design.md
    levels:
      unit:
        - super-fr:tests/unit/test_thing.py
    status: ci
    notes: ''
"""
)

GOOD_EPIC = """---
fr_schema: 1
issue: derio-net/super-fr#1
---
# Widgets, end to end

## Brief
Build widgets.

## Vocabulary
A widget.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | Widgets are round. | d1 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | widget-core | #2 | | The core. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals
Squares.
"""
GOOD_EPIC_REL = f"{ARTIFACT_ROOT}/epics/widgets.md"
GOOD_CHANGE_REL = f"{ARTIFACT_ROOT}/changes/feat__widget.yaml"
GOOD_CHANGE = "schema_version: 1\nbump: patch\nsummary: fix the widget\n"

GOOD_SPEC = f"""---
fr_schema: {ARTIFACT_KINDS["spec"].current_version}
---
# Thermosiphon rebuild

## 1. Problem

It leaks.

## 2. Goal

It does not leak.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2019-03-04-thermosiphon-rebuild | `derio-net/super-fr` | `2019-03-04-thermosiphon-rebuild` | — |
"""


GOOD_USAGE = (
    f"schema_version: {ARTIFACT_KINDS['usage'].current_version}\n"  # built, never typed
    + """run: 2019-03-04-feat-widget
captures:
  - host: h-3f9a2c1e
    harness: claude-code
    mode: host-worktree
    captured_at: '2019-03-04T00:00:00+00:00'
    at: [deliver]
    sessions:
      - session: s-one
        unavailable: transcript pruned
"""
)

GOOD_PROFILES = (
    f"schema_version: {ARTIFACT_KINDS['profiles'].current_version}\n"  # built, never typed
    + """profiles:
  dev:
    purpose: x
default: dev
forge:
  type: gitlab
  host: gitlab.example.com
ci:
  type: none
tracking:
  type: gitlab
"""
)

GOOD_OPS = (
    f"schema_version: {ARTIFACT_KINDS['ops'].current_version}\n"  # built, never typed
    + """ops:
  - id: fill-tank
    summary: Fill the header tank
    phase: post-merge
    check: test -e tank
"""
)

GOOD_PROBES = """schema_version: 1
probes:
  - id: tank-full
    run: test -e tank
"""

# A planless fix's carriers beside its run (spec 2026-12-batch-workflow-solo §D).
GOOD_FOLLOWUP_REL = f"{ARTIFACT_ROOT}/runs/2019-03-04-feat-widget.followup.yml"
GOOD_FOLLOWUP = (
    f"schema_version: {ARTIFACT_KINDS['followup'].current_version}\n"  # built, never typed
    + """tester:
  - id: refill
    phase: pre-merge
    action: Refill the header tank
    expect: The pump primes
"""
)
GOOD_TESTER_RESULTS_REL = f"{ARTIFACT_ROOT}/runs/2019-03-04-feat-widget.tester-results.yml"
GOOD_TESTER_RESULTS = (
    f"schema_version: {ARTIFACT_KINDS['tester-results'].current_version}\n"  # built
    + """results:
  - run: 2019-03-04-feat-widget
    step: refill
    ticket: t-1
    actor: operator
    at: '2019-03-04T00:00:00+00:00'
    outcome: ran
    evidence: primed
    tree: abc
    declaration: def
"""
)

FRAGMENT_REL = f"docs/acceptance/features/{PLAN_SLUG}.yaml"
GOOD_FRAGMENT = (
    f"schema_version: {ARTIFACT_KINDS['acceptance-fragment'].current_version}\n"  # built
    + f"""feature: {PLAN_SLUG}
repo: derio-net/super-fr
rows:
  - id: a-fragment-row
    capability: A capability
    acceptance: It works.
    origin:
      - spec:{PLAN_SLUG}#R1
    status: ci
  - id: a-row
    capability: A capability
    acceptance: It works too.
    origin:
      - spec:{PLAN_SLUG}#R2
    status: ci
amendments:
  - {{row: a-row, op: set-status, base: 0, status: unwired, notes: moved, why: it moved}}
"""
)


GOOD_WORKFLOW = (
    "workflow: fine\nschema: 1\nunit: run\nsteps:\n  - id: a\n    kind: cli\n    run: 'true'\n"
)
GOOD_STRATEGY = (
    Path(__file__).resolve().parents[2] / "plugins/super-fr/defaults/verifications/candidate.yaml"
).read_text()


GOOD_PIPELINE = (
    "name: acceptance-report\n"
    "jobs:\n"
    "  matrix:\n"
    "    steps:\n"
    "      - uses: actions/checkout@v7\n"
    "        with:\n"
    "          fetch-depth: 0\n"
    "      - name: Install fr\n"
    '        run: uv tool install "git+https://github.com/derio-net/super-fr@'
    + "0" * 40
    + '#subdirectory=packages/fr"  # v9.0.0\n'
)
"""A consumer's pinned, full-history acceptance pipeline (spec 2026-12-02-consumer-ci-pin)."""


def seed_good_repo(root: Path) -> dict[str, Path]:
    """One structurally valid live artifact per registered kind."""
    plan_dir = root / ARTIFACT_ROOT / "plans" / PLAN_SLUG
    meta = _w(root, f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/_meta.yaml", GOOD_META)
    _w(root, f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/_prose.md", "# Prose\n")
    _w(root, f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/01.yaml", GOOD_PHASE)
    assert plan_dir.is_dir()
    return {
        "plan": meta,
        "journal": _w(root, f"{ARTIFACT_ROOT}/journals/plans/{PLAN_SLUG}.md", GOOD_JOURNAL),
        "ops": _w(root, f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/ops.yaml", GOOD_OPS),
        "probes": _w(root, f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/probes.yaml", GOOD_PROBES),
        "run": _w(root, f"{ARTIFACT_ROOT}/runs/2019-03-04-feat-widget.yaml", GOOD_RUN),
        "acceptance-fragment": _w(root, FRAGMENT_REL, GOOD_FRAGMENT),
        "spec": _w(root, f"{ARTIFACT_ROOT}/specs/{PLAN_SLUG}-design.md", GOOD_SPEC),
        "epic": _w(root, GOOD_EPIC_REL, GOOD_EPIC),
        "change-fragment": _w(root, GOOD_CHANGE_REL, GOOD_CHANGE),
        "followup": _w(root, GOOD_FOLLOWUP_REL, GOOD_FOLLOWUP),
        "tester-results": _w(root, GOOD_TESTER_RESULTS_REL, GOOD_TESTER_RESULTS),
        "usage": _w(root, f"{ARTIFACT_ROOT}/usage/2019-03-04-feat-widget.yaml", GOOD_USAGE),
        "record": _w(root, GOOD_RECORD_REL, GOOD_RECORD),
        "profiles": _w(root, ".fr/profiles.yaml", GOOD_PROFILES),
        # The `agents` kind is a pair: one alone is reported missing its sibling.
        "agents": _seed_agents(root),
        # The configuration S1 moved into `.fr/` (spec 2026-11-19-event-driven-a-la-carte R9).
        "workflow-config": _w(root, ".fr/workflows/fine.yaml", GOOD_WORKFLOW),
        "verification-config": _w(root, ".fr/verifications/candidate.yaml", GOOD_STRATEGY),
        "models-config": _w(root, ".fr/models.yaml", "opencode:\n  hard: m\n"),
        "trackers-config": _w(root, ".fr/trackers.yaml", "github: {}\n"),
        "plan-config": _w(root, ".fr/plan-config.yaml", "plan: {}\n"),
        "isolation-allow": _w(root, ".fr/isolation-allow", "data/**\n"),
        "consumer-pipeline": _w(root, ".github/workflows/acceptance-report.yml", GOOD_PIPELINE),
    }


def _seed_agents(root: Path) -> Path:
    from fr.agents import write_agents

    written = write_agents(root)
    return next(p for p in written if p.stem == "fr-spec-reviewer")


QUIET_ONLY_KINDS = {"quiet-config", "settings-location", "gate-pass", "feature"}
"""Kinds that exist only under quiet or stealth (S1 R5, R11; an `after-merge/` directory's gate-pass
record, spec 2026-12-03 R7; a feature's own `feature.yaml`, spec 2026-12-12-fr-branch-layout
R4): a `repo` fixture has none."""

LIVE_KINDS = {name for name, kind in ARTIFACT_KINDS.items() if not kind.retired} - QUIET_ONLY_KINDS
"""Every kind a repo still writes: a retired one (the `matrix`, spec 2026-11-04 R19) has
no well-formed artifact, only a stale one `fr migrate artifacts --yes` removes."""

SEEDED_COUNT = len(LIVE_KINDS) + 1
"""One artifact per live kind, plus the `agents` kind's second file."""


# --- 1. a well-formed artifact of every kind passes -----------------------


def test_every_registered_kind_has_a_structure_validator() -> None:
    for name, kind in ARTIFACT_KINDS.items():
        assert callable(kind.validate), f"{name}: no structure validator (spec 3.F)"


def test_a_well_formed_artifact_of_every_kind_passes(tmp_path: Path) -> None:
    seeded = seed_good_repo(tmp_path)
    assert set(seeded) == LIVE_KINDS, "the fixture must cover every live registered kind"
    report = validate_repo(tmp_path)
    assert report.issues == (), [str(i) for i in report.issues]
    assert report.ok
    assert report.checked == SEEDED_COUNT


def test_validation_never_writes(tmp_path: Path) -> None:
    """It runs over files an operator has open; it may not touch one."""
    seeded = seed_good_repo(tmp_path)
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in seeded.values()}
    validate_repo(tmp_path)
    for path, (data, mtime) in before.items():
        assert path.read_bytes() == data
        assert path.stat().st_mtime_ns == mtime


def test_the_archive_is_never_validated(tmp_path: Path) -> None:
    """`implemented/` records what shipped; a validator that failed on it would
    make CI red over history nobody may rewrite (spec §2 non-goals)."""
    seed_good_repo(tmp_path)
    _w(tmp_path, f"{ARTIFACT_ROOT}/implemented/specs/2018-01-01-old-design.md", "no title here\n")
    _w(
        tmp_path,
        f"{ARTIFACT_ROOT}/implemented/plans/2018-01-01-old/_meta.yaml",
        "schema_version: 2\n",
    )
    assert validate_repo(tmp_path).ok


# --- 2. a missing required field names the file AND the field -------------

GOOD_RECORD_REL = (
    f"{ARTIFACT_ROOT}/runs/2019-03-04-feat-widget.records/implement-phase__phase-1.yaml"
)
GOOD_RECORD = (
    f"schema_version: {RECORD_SCHEMA_VERSION}\n"
    "run: 2019-03-04-feat-widget\n"
    "step: implement-phase\n"
    "item: phase/1\n"
    "ticks: [P1.T1.S1]\n"
    "journal:\n"
    "  - {kind: decision, title: kept the pump}\n"
)

MISSING_FIELD_CASES = {
    "plan": (
        f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/_meta.yaml",
        GOOD_META.replace("target_repo: derio-net/super-fr\n", ""),
        "target_repo",
    ),
    "journal": (
        f"{ARTIFACT_ROOT}/journals/plans/{PLAN_SLUG}.md",
        GOOD_JOURNAL.replace("kind=discovery ", ""),
        "kind",
    ),
    "ops": (
        f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/ops.yaml",
        GOOD_OPS.replace("    phase: post-merge\n", ""),
        "phase",
    ),
    "probes": (
        f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/probes.yaml",
        GOOD_PROBES.replace("  - id: tank-full\n    run:", "  - run:"),
        "id",
    ),
    "run": (
        f"{ARTIFACT_ROOT}/runs/2019-03-04-feat-widget.yaml",
        GOOD_RUN.replace("cursor: implement\n", ""),
        "cursor",
    ),
    "acceptance-fragment": (
        FRAGMENT_REL,
        GOOD_FRAGMENT.replace("    status: ci\n", ""),
        "status",
    ),
    "spec": (
        f"{ARTIFACT_ROOT}/specs/{PLAN_SLUG}-design.md",
        GOOD_SPEC.replace("# Thermosiphon rebuild\n", "Thermosiphon rebuild\n"),
        "title",
    ),
    "epic": (
        GOOD_EPIC_REL,
        GOOD_EPIC.replace("## Vocabulary\nA widget.\n\n", ""),
        "Vocabulary",
    ),
    "change-fragment": (
        GOOD_CHANGE_REL,
        GOOD_CHANGE.replace("bump: patch\n", ""),
        "bump",
    ),
    "followup": (
        GOOD_FOLLOWUP_REL,
        GOOD_FOLLOWUP.replace("    expect: The pump primes\n", ""),
        "expect",
    ),
    "tester-results": (
        GOOD_TESTER_RESULTS_REL,
        GOOD_TESTER_RESULTS.replace("    actor: operator\n", ""),
        "actor",
    ),
    "usage": (
        f"{ARTIFACT_ROOT}/usage/2019-03-04-feat-widget.yaml",
        GOOD_USAGE.replace("    at: [deliver]\n", ""),
        "at",
    ),
    "record": (
        GOOD_RECORD_REL,
        GOOD_RECORD.replace(", title: kept the pump", ""),
        "title",
    ),
    "profiles": (
        ".devcontainer/fr-profiles.yaml",
        GOOD_PROFILES.replace("  type: none\n", "  host: ci.example.com\n"),
        "type",
    ),
    # Its version is its content: an `@main` install is stale, and says how to move it.
    "consumer-pipeline": (
        ".github/workflows/acceptance-report.yml",
        GOOD_PIPELINE.replace("0" * 40, "main").replace("  # v9.0.0", ""),
        "fr migrate artifacts --yes",
    ),
    "agents": (
        ".claude/agents/fr-spec-reviewer.md",
        "---\nname: fr-spec-reviewer\ndescription: x\n---\nbody\n",
        "fr_artifact_version",
    ),
}


def test_the_missing_field_cases_cover_every_kind() -> None:
    from fr.artifacts.registry import no_stamp_write

    # A location-stamped kind (S1 §D) has no required fields: its validator is its reader,
    # exercised by test_migration_config_kinds.py.
    located = {n for n, k in ARTIFACT_KINDS.items() if k.write_version is no_stamp_write}
    assert set(MISSING_FIELD_CASES) == LIVE_KINDS - located


def test_a_matrix_of_the_retired_kind_is_reported_as_retired(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    _w(tmp_path, "docs/acceptance/matrix.yaml", GOOD_MATRIX)

    report = validate_repo(tmp_path)

    (issue,) = [i for i in report.issues if i.kind == "matrix"]
    assert "retired kind: run fr migrate artifacts --yes" in issue.message


@pytest.mark.parametrize("kind_name", sorted(MISSING_FIELD_CASES))
def test_a_missing_required_field_fails_naming_file_and_field(
    tmp_path: Path, kind_name: str
) -> None:
    seed_good_repo(tmp_path)
    rel, corrupted, field = MISSING_FIELD_CASES[kind_name]
    _w(tmp_path, rel, corrupted)

    report = validate_repo(tmp_path)
    assert not report.ok
    mine = [i for i in report.issues if i.kind == kind_name]
    assert mine, f"{kind_name}: no issue reported for a missing `{field}`"
    rendered = "\n".join(str(i) for i in mine)
    assert Path(rel).name in rendered, f"the file is not named: {rendered}"
    assert field in rendered, f"the field is not named: {rendered}"


def test_only_the_corrupt_artifact_is_reported(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    rel, corrupted, _ = MISSING_FIELD_CASES["run"]
    _w(tmp_path, rel, corrupted)
    report = validate_repo(tmp_path)
    assert {i.kind for i in report.issues} == {"run"}
    assert report.checked == SEEDED_COUNT, "a failure must not stop the other kinds"


def test_a_cross_reference_that_does_not_resolve_is_caught(tmp_path: Path) -> None:
    """Spec §3.F asks for resolvable cross-references: a run's cursor must name
    a step the run actually records."""
    seed_good_repo(tmp_path)
    _w(
        tmp_path,
        f"{ARTIFACT_ROOT}/runs/2019-03-04-feat-widget.yaml",
        GOOD_RUN.replace("cursor: implement", "cursor: nonesuch"),
    )
    report = validate_repo(tmp_path)
    assert not report.ok
    assert "nonesuch" in "\n".join(str(i) for i in report.issues)


# The run cursor's per-unit map (spec `2026-09-20-unit-record-unification-design.md`
# §4.A/§4.B). `advance`/`claim`/`resolve`/`adopt` build every key and every
# record themselves, so a violation below only ever arrives by hand-edit or a
# bad merge — exactly the threat model `.claude/rules/artifact-versioning.md`
# names for a git-tracked, hand-editable artifact, which is why these are typed
# YAML and not captures: they are files fr would never write.

RUN_PATH = f"{ARTIFACT_ROOT}/runs/2019-03-04-feat-widget.yaml"


def _run_with_units(units_yaml: str, *, step: str = "implement") -> str:
    old = f"  {step}:\n    state: {'done' if step == 'brainstorm' else 'running'}\n"
    assert old in GOOD_RUN
    return GOOD_RUN.replace(old, old + "    units:\n" + units_yaml)


def _problems(tmp_path: Path, units_yaml: str, *, step: str = "implement") -> str:
    seed_good_repo(tmp_path)
    _w(tmp_path, RUN_PATH, _run_with_units(units_yaml, step=step))
    report = validate_repo(tmp_path)
    return "\n".join(str(i) for i in report.issues)


def test_a_run_recording_grouped_units_is_valid(tmp_path: Path) -> None:
    """The shape `fr run advance` writes: a grouped member carrying a state and
    an open, claimed attempt — or the validator fails fr's own output in CI."""
    assert (
        _problems(
            tmp_path,
            "      phase/1/implement-phase:\n"
            "        state: running\n"
            "        attempts:\n"
            "          - dispatched: '2019-03-04T00:00:00'\n"
            "            agent_type: super-fr:fr-phase-executor\n",
        )
        == ""
    )


def test_a_done_unit_with_no_attempts_is_valid(tmp_path: Path) -> None:
    """What `fr run adopt` writes for a phase it FOUND complete: fr never
    dispatched it, and an empty history is the honest record of that."""
    assert _problems(tmp_path, "      phase/1/implement-phase:\n        state: done\n") == ""


def test_a_manual_marker_is_valid(tmp_path: Path) -> None:
    assert _problems(tmp_path, "      phase/7:\n        state: manual\n") == ""


def test_a_flat_fan_out_unit_with_a_state_and_no_attempts_is_valid(tmp_path: Path) -> None:
    """`phase/<n>` is not ONLY gh#496's manual marker. A flat `for_each: phase`
    step — one with no member steps — records its phases under the same key
    with an ordinary state, and a real captured cursor carries exactly that
    (`tests/fixtures/run_cursors/v1/2026-09-09-feat-issue-464.yaml`,
    `phase/1: pending`). What the two have in common, and what is enforced, is
    that fr never dispatches a `phase/<n>` unit: see the next test."""
    assert _problems(tmp_path, "      phase/1:\n        state: pending\n") == ""


def test_attempts_on_a_phase_level_unit_are_refused(tmp_path: Path) -> None:
    """§4.B: `phase/<n>` never has attempts. fr dispatches MEMBERS of a phase
    (`phase/<n>/<member>`), never the phase; an attempt here claims a dispatch
    nothing in fr can perform."""
    problems = _problems(
        tmp_path,
        "      phase/7:\n"
        "        state: manual\n"
        "        attempts:\n"
        "          - dispatched: '2019-03-04T00:00:00'\n"
        "            returned: '2019-03-04T01:00:00'\n"
        "            outcome: done\n",
    )
    assert "phase/7" in problems and "attempts" in problems


def test_a_state_on_a_flat_steps_unit_is_refused(tmp_path: Path) -> None:
    """§4.B: `step/<step-id>` carries NO state — `StepRecord.state` is that
    fact's one home, and a fact with two homes is what this shape exists to
    stop. Two homes drift; then `status` and `advance` disagree."""
    problems = _problems(
        tmp_path,
        "      step/brainstorm:\n"
        "        state: done\n"
        "        attempts:\n"
        "          - dispatched: '2019-03-04T00:00:00'\n"
        "            returned: '2019-03-04T01:00:00'\n"
        "            outcome: done\n",
        step="brainstorm",
    )
    assert "step/brainstorm" in problems and "state" in problems


def test_a_flat_steps_unit_without_a_state_is_valid(tmp_path: Path) -> None:
    assert (
        _problems(
            tmp_path,
            "      step/brainstorm:\n"
            "        attempts:\n"
            "          - dispatched: '2019-03-04T00:00:00'\n"
            "            returned: '2019-03-04T01:00:00'\n"
            "            outcome: done\n",
            step="brainstorm",
        )
        == ""
    )


def test_a_grouped_unit_with_no_state_is_refused(tmp_path: Path) -> None:
    """The mirror image: a grouped member's state has NO other home, so a
    member without one is a unit nobody can advance past."""
    problems = _problems(
        tmp_path,
        "      phase/1/implement-phase:\n"
        "        attempts:\n"
        "          - dispatched: '2019-03-04T00:00:00'\n",
    )
    assert "phase/1/implement-phase" in problems and "state" in problems


def test_a_unit_that_records_nothing_at_all_is_refused(tmp_path: Path) -> None:
    """A `step/` unit with no attempts has no state either, so it says nothing."""
    problems = _problems(tmp_path, "      step/brainstorm: {}\n", step="brainstorm")
    assert "step/brainstorm" in problems


def test_a_run_with_malformed_attempts_fails(tmp_path: Path) -> None:
    """A bare mapping where a list of attempts belongs is a structural
    problem, not a shape `RunState` accepts silently."""
    problems = _problems(
        tmp_path,
        "      phase/1/implement-phase:\n"
        "        state: running\n"
        "        attempts:\n"
        "          dispatched: '2019-03-04T00:00:00'\n",
    )
    assert "attempts" in problems


def test_a_run_with_an_ungrammatical_unit_key_fails(tmp_path: Path) -> None:
    """A unit key is `step/<id>`, `phase/<n>/<member>` or `phase/<n>` and
    nothing else."""
    problems = _problems(tmp_path, "      implement-phase:\n        state: running\n")
    assert "implement-phase" in problems and "not a unit key" in problems


def test_a_run_with_two_open_attempts_for_one_unit_fails(tmp_path: Path) -> None:
    """At most one open attempt per unit — the invariant the whole
    double-dispatch refusal rests on (spec §4.B/§4.C). Two open records mean
    two writers for one worktree, which is the failure #499 describes."""
    problems = _problems(
        tmp_path,
        "      phase/1/implement-phase:\n"
        "        state: running\n"
        "        attempts:\n"
        "          - dispatched: '2019-03-04T00:00:00'\n"
        "          - dispatched: '2019-03-04T01:00:00'\n",
    )
    assert "2 open attempts" in problems


def test_a_run_whose_open_attempt_is_not_the_last_fails(tmp_path: Path) -> None:
    """ "Open" is defined as the LAST element with no `returned`. An earlier
    element left open means the list is not the ordered history it claims to
    be, and every reader that takes `[-1]` would report the wrong holder."""
    problems = _problems(
        tmp_path,
        "      phase/1/implement-phase:\n"
        "        state: running\n"
        "        attempts:\n"
        "          - dispatched: '2019-03-04T00:00:00'\n"
        "          - dispatched: '2019-03-04T01:00:00'\n"
        "            returned: '2019-03-04T02:00:00'\n"
        "            outcome: done\n",
    )
    assert "LAST" in problems


@pytest.mark.parametrize("legacy", ["items", "dispatch"])
def test_a_legacy_unit_map_on_a_current_cursor_fails_naming_it(tmp_path: Path, legacy: str) -> None:
    """The live model is v5 ONLY. A v4 map under a current stamp is a file that
    declares a shape it does not have — reported, never silently read."""
    seed_good_repo(tmp_path)
    body = (
        "      phase/1/implement-phase: done\n"
        if legacy == "items"
        else ("      phase/1/implement-phase:\n        - dispatched: '2019-03-04T00:00:00'\n")
    )
    _w(
        tmp_path,
        RUN_PATH,
        GOOD_RUN.replace(
            "  implement:\n    state: running\n",
            f"  implement:\n    state: running\n    {legacy}:\n{body}",
        ),
    )
    report = validate_repo(tmp_path)
    assert not report.ok
    assert legacy in "\n".join(str(i) for i in report.issues)


def test_a_top_level_accounting_map_on_a_current_cursor_fails(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    _w(tmp_path, RUN_PATH, GOOD_RUN + "accounting:\n  phase/1/implement-phase:\n    at: x\n")
    report = validate_repo(tmp_path)
    assert not report.ok
    assert "accounting" in "\n".join(str(i) for i in report.issues)


# --- 3. stamps: unknown fails, newer fails closed -------------------------


def test_an_unknown_stamp_version_fails(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    _w(
        tmp_path,
        f"{ARTIFACT_ROOT}/runs/2019-03-04-feat-widget.yaml",
        GOOD_RUN.replace(RUN_STAMP, "schema_version: two\n"),
    )
    report = validate_repo(tmp_path)
    assert not report.ok
    rendered = "\n".join(str(i) for i in report.issues)
    assert "schema_version" in rendered
    assert "2019-03-04-feat-widget.yaml" in rendered


def test_a_stamp_newer_than_this_fr_fails_closed_with_an_upgrade_message(tmp_path: Path) -> None:
    """Spec §2: downgrades are a non-goal. A newer artifact is not something to
    rewrite, it is a signal that this fr is behind."""
    seeded = seed_good_repo(tmp_path)
    journal = seeded["journal"]
    journal.write_text("<!-- fr:journal-schema=99 -->\n" + journal.read_text())
    before = journal.read_bytes()

    report = validate_repo(tmp_path)
    assert not report.ok
    rendered = "\n".join(str(i) for i in report.issues)
    assert "99" in rendered
    assert "upgrade" in rendered.lower(), f"no upgrade instruction: {rendered}"
    assert journal.read_bytes() == before, "a newer artifact must never be rewritten"


def test_a_stale_stamp_is_reported_as_stale(tmp_path: Path) -> None:
    """Plans are the one kind above version 1; a v1 plan is stale, and the
    message must send the operator to the migration, not to a text editor."""
    seed_good_repo(tmp_path)
    _w(
        tmp_path,
        f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/_meta.yaml",
        GOOD_META.replace("schema_version: 2", "schema_version: 1"),
    )
    report = validate_repo(tmp_path)
    assert not report.ok
    rendered = "\n".join(str(i) for i in report.issues)
    assert "fr migrate artifacts" in rendered


def test_validate_artifact_takes_one_path(tmp_path: Path) -> None:
    seeded = seed_good_repo(tmp_path)
    assert validate_artifact(artifact_kind("spec"), seeded["spec"]) == ()


# --- 4. the duplicated section block (the real corruption) ----------------


def _splice_like_commit_7ece5a9(spec_text: str, replacement: str) -> str:
    """Reproduce the bad splice verbatim: `index` finds the FIRST occurrence,
    which here is an inline mention inside the prose, so `end < start` and the
    tail is re-appended."""
    start = spec_text.index("## Test Plan")
    end = spec_text.index("## Implementation Plans")
    return spec_text[:start] + replacement + spec_text[end:]


SPLICEABLE_SPEC = f"""---
fr_schema: {ARTIFACT_KINDS["spec"].current_version}
---
# Thermosiphon rebuild

## 1. Problem

`fr.spec` parses `## Implementation Plans` into `PlanRef(plan, repo, file, …)`;
`PlanMeta` carries `target_repo`.

## 2. Goal

It does not leak.

## Test Plan

1. Old step.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2019-03-04-thermosiphon-rebuild | `derio-net/super-fr` | `2019-03-04-thermosiphon-rebuild` | — |
"""


def test_a_duplicated_section_block_is_caught(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    spliced = _splice_like_commit_7ece5a9(SPLICEABLE_SPEC, "## Test Plan\n\n1. New step.\n\n")
    assert spliced.count("## 2. Goal") == 2, "the fixture must actually be duplicated"
    path = _w(tmp_path, f"{ARTIFACT_ROOT}/specs/{PLAN_SLUG}-design.md", spliced)

    issues = validate_artifact(artifact_kind("spec"), path)
    rendered = "\n".join(str(i) for i in issues)
    assert issues, "a duplicated section block passed validation"
    assert "2. Goal" in rendered, rendered
    assert "duplicat" in rendered.lower(), rendered


def test_a_heading_fused_mid_sentence_is_caught(tmp_path: Path) -> None:
    """The other half of the same corruption, verbatim from the damaged file:

        ## Implementation Plans` into `PlanRef(plan, repo, file, …)`; `PlanMeta` carries

    A heading line whose inline code never closes is prose that a heading was
    spliced into.
    """
    seed_good_repo(tmp_path)
    fused = (
        f"---\nfr_schema: {ARTIFACT_KINDS['spec'].current_version}\n---\n# Thermosiphon rebuild\n\n"
        "## Implementation Plans` into `PlanRef(plan, repo, file, …)`; `PlanMeta` carries\n"
        "`target_repo` and `parent_plan`.\n"
    )
    path = _w(tmp_path, f"{ARTIFACT_ROOT}/specs/{PLAN_SLUG}-design.md", fused)

    issues = validate_artifact(artifact_kind("spec"), path)
    assert issues, "a heading fused mid-sentence passed validation"
    assert "fused" in "\n".join(str(i) for i in issues).lower()


def test_a_legitimate_inline_mention_of_a_heading_is_not_flagged(tmp_path: Path) -> None:
    """`## Implementation Plans` inside backticks is ordinary prose — three live
    specs in this repo do it, and a validator that fails them is a validator
    that gets switched off."""
    seed_good_repo(tmp_path)
    path = _w(tmp_path, f"{ARTIFACT_ROOT}/specs/{PLAN_SLUG}-design.md", SPLICEABLE_SPEC)
    assert validate_artifact(artifact_kind("spec"), path) == ()


def test_headings_inside_a_code_fence_are_not_sections(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    path = _w(
        tmp_path,
        f"{ARTIFACT_ROOT}/specs/{PLAN_SLUG}-design.md",
        GOOD_SPEC + "\n```\n# Before\n...\n# Before\n```\n",
    )
    assert validate_artifact(artifact_kind("spec"), path) == ()


# --- the CLI --------------------------------------------------------------


def _invoke(repo: Path, argv: list[str]):
    return runner_cli.invoke(app, argv, env={**os.environ, "FR_REPO_ROOT": str(repo)})


def test_cli_passes_on_a_clean_repo(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    result = _invoke(tmp_path, ["validate", "artifacts"])
    assert result.exit_code == 0, result.output
    assert str(SEEDED_COUNT) in result.output


def test_cli_fails_naming_the_file_and_the_field(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    rel, corrupted, field = MISSING_FIELD_CASES["acceptance-fragment"]
    _w(tmp_path, rel, corrupted)
    result = _invoke(tmp_path, ["validate", "artifacts"])
    assert result.exit_code == 1, result.output
    assert Path(rel).name in result.output
    assert field in result.output


def test_cli_kind_filter_checks_only_that_kind(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    rel, corrupted, _ = MISSING_FIELD_CASES["acceptance-fragment"]
    _w(tmp_path, rel, corrupted)
    assert _invoke(tmp_path, ["validate", "artifacts", "--kind", "spec"]).exit_code == 0
    assert (
        _invoke(tmp_path, ["validate", "artifacts", "--kind", "acceptance-fragment"]).exit_code == 1
    )


def test_cli_rejects_an_unknown_kind(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    result = _invoke(tmp_path, ["validate", "artifacts", "--kind", "brainstorm"])
    assert result.exit_code == 2, result.output
    assert "brainstorm" in result.output


# --- this repo's own artifacts -------------------------------------------


def test_this_repos_own_artifacts_are_structurally_valid() -> None:
    """What `.github/workflows/ci.yml` runs, run here too: the gate fails in
    the test suite (fast, local) before it fails in CI. With the same allowance as CI
    (`--allow-migratable`, R27): a stale file a registered migration moves passes; one a
    migration refuses, one none reaches and one newer than this fr still fail."""
    report = validate_repo(REPO_ROOT, allow_migratable=True)
    assert report.ok, "\n".join(str(i) for i in report.issues)
    assert report.checked > 0


# --- review r4-f1: a duplicate YAML key is a SILENT drop ------------------


def test_a_duplicated_key_in_a_fragment_is_caught_not_silently_dropped(tmp_path: Path) -> None:
    """This is a bug this repo actually shipped, on this very branch.

    `docs/acceptance/matrix.yaml` carried `levels:` twice on one row. PyYAML
    keeps the LAST occurrence, so the first block — the ref to
    `test_artifact_registry.py` — vanished: absent from the committed reports,
    invisible to `fr acceptance check`, and invisible to this validator, which
    only ever saw the mapping PyYAML handed back. A row that reads as valid
    while quietly dropping half of what it claims is worse than a red row.
    """
    seed_good_repo(tmp_path)
    fragment = tmp_path / FRAGMENT_REL
    fragment.write_text(
        GOOD_FRAGMENT.replace(
            "    origin:\n",
            "    levels:\n      unit:\n        - super-fr:tests/x.py\n"
            "    levels:\n      int:\n        - super-fr:tests/y.py\n    origin:\n",
            1,
        )
    )

    report = validate_repo(tmp_path)

    assert not report.ok
    problems = " ".join(str(i) for i in report.issues)
    assert "duplicate key" in problems
    assert "levels" in problems


@pytest.mark.parametrize(
    ("kind", "rel", "text"),
    [
        (
            "plan",
            f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/_meta.yaml",
            GOOD_META + "plan: 2019-03-04-thermosiphon-rebuild\n",
        ),
        (
            "run",
            f"{ARTIFACT_ROOT}/runs/2019-03-04-feat-widget.yaml",
            "cursor: implement\n" + GOOD_RUN,
        ),
        # review r5-c4: a plan is a FOLDER of YAML carriers and `NN.yaml` is
        # the one that matters — tick state lives there. A second `state:`
        # block silently replaces the first, un-ticking completed steps, and
        # `parse()`'s `yaml.safe_load` reports nothing.
        (
            "plan phase",
            f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/01.yaml",
            GOOD_PHASE
            + 'state:\n  steps:\n    P1.T1.S1:\n      state: " "\n      ticked_at: null\n'
            "      note: null\n  completion:\n    at: null\n    note: null\n"
            "    observed_prs: []\n",
        ),
    ],
)
def test_a_duplicated_key_is_caught_in_every_yaml_carrier(
    tmp_path: Path, kind: str, rel: str, text: str
) -> None:
    """The same silent drop is available to plans and runs. `_load_mapping` is
    shared, so the detector belongs there rather than in the matrix validator
    alone — and a duplicate `schema_version` is also what makes the migration
    runner's stamp writer chase a key the reader never sees (see
    `test_migration_runner.py::test_a_stamp_that_does_not_move...`)."""
    seed_good_repo(tmp_path)
    _w(tmp_path, rel, text)

    report = validate_repo(tmp_path)

    assert not report.ok
    assert "duplicate key" in " ".join(str(i) for i in report.issues)


def test_a_duplicate_state_block_in_a_phase_file_un_ticks_steps_invisibly(
    tmp_path: Path,
) -> None:
    """The concrete damage behind r5-c4, spelled out: the second `state:`
    block wins, so every step the first one marked done reads as pending —
    and `fr validate artifacts` said the plan was fine.
    """
    import yaml as _yaml

    seed_good_repo(tmp_path)
    ticked = GOOD_PHASE.replace('state: " "', 'state: "x"')
    unticked_tail = (
        "state:\n  steps:\n    P1.T1.S1:\n"
        '      state: " "\n      ticked_at: null\n      note: null\n'
        "  completion:\n    at: null\n    note: null\n    observed_prs: []\n"
    )
    _w(tmp_path, f"{ARTIFACT_ROOT}/plans/{PLAN_SLUG}/01.yaml", ticked + unticked_tail)

    # PyYAML really does drop the ticked block, silently.
    loaded = _yaml.safe_load(
        (tmp_path / ARTIFACT_ROOT / "plans" / PLAN_SLUG / "01.yaml").read_text()
    )
    assert loaded["state"]["steps"]["P1.T1.S1"]["state"] == " "

    report = validate_repo(tmp_path)

    assert not report.ok
    problems = " ".join(str(i) for i in report.issues)
    assert "duplicate key" in problems
    assert "01.yaml" in problems


def test_a_structurally_clean_plan_folder_still_validates(tmp_path: Path) -> None:
    """The strict load added for r5-c4 must not start rejecting good plans."""
    seed_good_repo(tmp_path)

    assert validate_repo(tmp_path).ok


# =========================================================================
# File-system answers are findings too (review r5-e11)
# =========================================================================


def test_a_symlinked_artifact_is_followed_and_validated_once(tmp_path: Path) -> None:
    """Following is right — the symlink's target is the real content. Counting
    it twice is not: an operator fixing one file would see two identical
    complaints."""
    seed_good_repo(tmp_path)
    real_dir = tmp_path / "elsewhere"
    real_dir.mkdir()
    real = real_dir / Path(FRAGMENT_REL).name
    real.write_text(GOOD_FRAGMENT.replace("status: ci", "status: not-a-status", 1))
    fragment = tmp_path / FRAGMENT_REL
    fragment.unlink()
    fragment.symlink_to(real)

    report = validate_repo(tmp_path)

    fragment_issues = [i for i in report.issues if i.kind == "acceptance-fragment"]
    assert len(fragment_issues) == 1, fragment_issues


def test_an_artifact_path_that_is_a_directory_is_reported(tmp_path: Path) -> None:
    """`iter_paths_of`'s `is_file()` filter made this silent — the plan simply
    stopped being validated, and nothing said so."""
    seed_good_repo(tmp_path)
    meta = tmp_path / ARTIFACT_ROOT / "plans" / PLAN_SLUG / "_meta.yaml"
    meta.unlink()
    meta.mkdir()

    report = validate_repo(tmp_path)

    problems = " ".join(str(i) for i in report.issues)
    assert not report.ok
    assert "is a directory" in problems
    assert "_meta.yaml" in problems


def test_an_unreadable_artifact_is_a_failure_naming_it(tmp_path: Path) -> None:
    import os

    seed_good_repo(tmp_path)
    fragment = tmp_path / FRAGMENT_REL
    os.chmod(fragment, 0o000)
    try:
        report = validate_repo(tmp_path)
    finally:
        os.chmod(fragment, 0o644)

    problems = " ".join(str(i) for i in report.issues)
    assert not report.ok
    assert fragment.name in problems
    assert "cannot be read" in problems


def test_non_utf8_bytes_are_a_failure_naming_the_file(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    fragment = tmp_path / FRAGMENT_REL
    fragment.write_bytes(b"schema_version: 1\nrows: \xff\xfe\n")

    report = validate_repo(tmp_path)

    problems = " ".join(str(i) for i in report.issues)
    assert not report.ok
    assert fragment.name in problems
    assert "UTF-8" in problems


# --- repo-authored workflow shapes ---------------------------------------


def test_a_broken_repo_authored_workflow_shape_is_reported(tmp_path: Path) -> None:
    """Not an artifact KIND — no stamp, no migration, no `current_version` —
    but a repo whose shapes do not parse is broken in exactly the way this
    command reports. `fr workflow check` stays the shapes' own validator."""
    seed_good_repo(tmp_path)
    _w(
        tmp_path,
        ".fr/workflows/broken.yaml",
        "workflow: broken\nschema: 1\nunit: run\n"
        "steps:\n  - id: a\n    kind: agent\n    needs: [ghost]\n",
    )

    report = validate_repo(tmp_path)

    problems = " ".join(str(i) for i in report.issues)
    assert not report.ok
    assert "broken.yaml" in problems
    assert "ghost" in problems


def test_workflow_shapes_are_not_a_registered_artifact_kind() -> None:
    """Registering them would mean inventing a stamp, a migration chain and a
    `current_version` for a hand-authored file."""
    from fr.artifacts.registry import ARTIFACT_KINDS

    assert "workflow" not in ARTIFACT_KINDS


def test_a_valid_repo_authored_shape_does_not_fail_validation(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    _w(tmp_path, ".fr/workflows/other.yaml", GOOD_WORKFLOW.replace("fine", "other"))

    assert validate_repo(tmp_path).ok


# --- acceptance fragments (spec 2026-11-04-repo-feature-settings R19) -----


def _fragment_problems(tmp_path: Path, text: str, *, sibling: str | None = None) -> str:
    seed_good_repo(tmp_path)
    _w(tmp_path, FRAGMENT_REL, text)
    if sibling is not None:
        _w(tmp_path, "docs/acceptance/features/2019-03-05-other.yaml", sibling)
    report = validate_repo(tmp_path)
    return "\n".join(str(i) for i in report.issues if i.kind == "acceptance-fragment")


def test_a_valid_fragment_passes(tmp_path: Path) -> None:
    version = ARTIFACT_KINDS["acceptance-fragment"].current_version
    sibling = (
        f"schema_version: {version}\nfeature: 2019-03-05-other\nrepo: derio-net/super-fr\n"
        "rows: []\n"
    )
    assert _fragment_problems(tmp_path, GOOD_FRAGMENT, sibling=sibling) == ""


def test_a_fragment_with_a_duplicate_key_fails_naming_the_file(tmp_path: Path) -> None:
    problems = _fragment_problems(tmp_path, GOOD_FRAGMENT + "repo: derio-net/super-fr\n")
    assert f"{PLAN_SLUG}.yaml" in problems and "duplicate" in problems, problems


def test_a_fragment_with_a_bad_op_fails_naming_the_file(tmp_path: Path) -> None:
    problems = _fragment_problems(tmp_path, GOOD_FRAGMENT.replace("op: set-status", "op: bend"))
    assert f"{PLAN_SLUG}.yaml" in problems and "bend" in problems, problems


def test_fragments_disagreeing_on_repo_fail_naming_the_file(tmp_path: Path) -> None:
    sibling = "feature: 2019-03-05-other\nrepo: derio-net/elsewhere\nrows: []\n"
    problems = _fragment_problems(tmp_path, GOOD_FRAGMENT, sibling=sibling)
    assert "2019-03-05-other.yaml" in problems and "derio-net/elsewhere" in problems, problems


def test_a_fragment_whose_feature_is_not_its_name_fails(tmp_path: Path) -> None:
    problems = _fragment_problems(
        tmp_path, GOOD_FRAGMENT.replace(f"feature: {PLAN_SLUG}", "feature: 2019-03-05-other")
    )
    assert "feature" in problems, problems


# --- spec stamp 2: the requirements table (spec 2026-11-26-spec-requirements-table R7)


def _stamped_spec(tmp_path: Path, requirements: str, *, stamp: bool = True) -> Path:
    front = "---\nfr_schema: 2\n---\n" if stamp else ""
    path = tmp_path / "s-design.md"
    path.write_text(f"{front}# S\n\n## Requirements\n\n{requirements}\n## Design\n\nProse.\n")
    return path


def _line_of(path: Path, needle: str) -> int:
    return path.read_text().splitlines().index(needle) + 1


def test_a_stamped_two_column_table_spec_is_valid(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(tmp_path, "| ID | Requirement |\n|----|----|\n| R1 | a \\| b |\n")
    assert validate_spec(path) == []


def test_a_stamped_spec_with_a_list_line_is_refused_naming_it(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(tmp_path, "| ID | Requirement |\n|----|----|\n| R1 | a |\n\nR2. x\n")
    [problem] = validate_spec(path)
    assert problem.startswith(f"line {_line_of(path, 'R2. x')}: stamped fr_schema 2")
    assert "| ID | Requirement |" in problem


def test_a_stamped_spec_with_only_a_list_is_refused_on_every_line(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(tmp_path, "R1. x\nR2. y\n")
    problems = validate_spec(path)
    assert [p.split(":")[0] for p in problems] == [
        f"line {_line_of(path, 'R1. x')}",
        f"line {_line_of(path, 'R2. y')}",
    ]


def test_a_stamped_spec_with_a_three_cell_row_is_refused_naming_it(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(tmp_path, "| ID | Requirement |\n|----|----|\n| R1 | a | b |\n")
    [problem] = validate_spec(path)
    assert problem.startswith(f"line {_line_of(path, '| R1 | a | b |')}:")
    assert "3 cells, expected 2" in problem


def test_a_stamped_legacy_table_spec_is_not_refused(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(
        tmp_path, "| id | requirement | source |\n|---|---|---|\n| R1 | a | input |\n"
    )
    assert validate_spec(path) == []


def test_an_unstamped_list_spec_is_not_checked_for_the_form(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(tmp_path, "R1. x\nR2. y\n", stamp=False)
    assert validate_spec(path) == []


def test_a_stamped_spec_with_a_lettered_list_line_is_refused_and_a_lettered_row_is_not(
    tmp_path: Path,
) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(tmp_path, "| ID | Requirement |\n|----|----|\n| R9a | a |\n\nR9b. x\n")
    [problem] = validate_spec(path)
    assert problem.startswith(f"line {_line_of(path, 'R9b. x')}: stamped fr_schema 2")


def test_a_stamped_spec_with_a_broken_row_inside_the_table_is_refused(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(
        tmp_path, "| ID | Requirement |\n|----|----|\n| R1 | a |\n| R2 | b\n| R3 | c |\n"
    )
    [problem] = validate_spec(path)
    assert problem.startswith(f"line {_line_of(path, '| R2 | b')}:")
    assert "not a whole row" in problem


def test_a_stamped_spec_whose_header_has_no_delimiter_row_is_refused(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(tmp_path, "| ID | Requirement |\n| R1 | a |\n")
    [problem] = validate_spec(path)
    assert problem.startswith(f"line {_line_of(path, '| R1 | a |')}:")
    assert "delimiter row" in problem


def test_a_stamped_table_spec_with_r_word_prose_is_valid(tmp_path: Path) -> None:
    from fr.artifacts.structure import validate_spec

    path = _stamped_spec(
        tmp_path, "Rationale. see below\n\n| ID | Requirement |\n|----|----|\n| R1 | a |\n"
    )
    assert validate_spec(path) == []


def test_a_spec_stamped_past_two_is_still_refused_for_a_list_line(tmp_path: Path) -> None:
    """Lens l-tests-r3: the form check runs at `stamp >= 2`, not `== 2`. Through
    `fr validate artifacts` a stamp newer than this fr is reported by the stamp check
    alone, which stops there; `validate_spec` itself still refuses the list line."""
    from fr.artifacts.structure import validate_spec

    path = tmp_path / "s-design.md"
    path.write_text("---\nfr_schema: 5\n---\n# S\n\n## Requirements\n\nR1. x\n")
    [problem] = validate_spec(path)
    assert problem.startswith(f"line {_line_of(path, 'R1. x')}: stamped fr_schema 5")
    [issue] = [str(i) for i in validate_artifact(artifact_kind("spec"), path)]
    assert "written for spec artifact version 5" in issue and "upgrade fr" in issue


# --- the gate-pass kind (spec 2026-12-03-metadata-off-product-branch R7) ----------------


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("schema_version: 1\npasses:\n  - {gate: tester, walks: ran, at: '2026-12-08', pr: 5}\n",
         None),
        ("schema_version: 1\npasses:\n  - {gate: tester, walks: owed, at: x, pr: 5}\n",
         "names its tracker"),
        ("schema_version: 1\npasses:\n  - {gate: qa, walks: ran, at: x, pr: 5}\n",
         "not a post-merge gate"),
        ("schema_version: 1\npasses:\n  - {gate: tester, walks: ran, at: x}\n", "pr"),
        ("schema_version: 1\npasses: []\nextra: 1\n", "extra"),
    ],
)  # fmt: skip
def test_the_gate_pass_validator(tmp_path: Path, text: str, problem: str | None) -> None:
    path = _w(tmp_path, "ledger/feat__a/gate-passes.yaml", text)
    found = artifact_kind("gate-pass").validate(path)
    if problem is None:
        assert found == []
    else:
        assert found and problem in "\n".join(found), found


# --- strict by default everywhere; this repo's CI passes --allow-migratable (R27, p7-r3) ---


def _stale_plan_repo(tmp_path: Path) -> None:
    """A journal one hop behind (3 -> 4 is a registered, in-file migration)."""
    seed_good_repo(tmp_path)
    journal = tmp_path / f"{ARTIFACT_ROOT}/journals/plans/p.md"
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text(
        "<!-- fr:journal-schema=3 -->\n# Journal: p\n\n"
        "<!-- fr:journal kind=discovery scope=plan id=d1 created=2026-01-01T00:00:00 -->\n"
        "### d1 · discovery · t\n\nbody\n"
    )


def test_in_ci_a_stale_artifact_still_fails_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p7-r3: a CI marker does not loosen the check; a consumer's CI stays strict."""
    _stale_plan_repo(tmp_path)
    monkeypatch.setenv("CI", "true")

    assert _invoke(tmp_path, ["validate", "artifacts"]).exit_code == 1


def test_allow_migratable_passes_the_same_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stale_plan_repo(tmp_path)
    monkeypatch.setenv("CI", "true")

    result = _invoke(tmp_path, ["validate", "artifacts", "--allow-migratable"])

    assert result.exit_code == 0, result.output
    assert "stale, migratable" in result.output


def test_strict_is_not_an_option_any_more(tmp_path: Path) -> None:
    seed_good_repo(tmp_path)
    assert _invoke(tmp_path, ["validate", "artifacts", "--strict"]).exit_code == 2


def test_outside_ci_a_stale_artifact_still_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stale_plan_repo(tmp_path)
    for name in ("CI", "GITHUB_ACTIONS", "GITLAB_CI", "BUILDKITE", "JENKINS_URL"):
        monkeypatch.delenv(name, raising=False)

    assert _invoke(tmp_path, ["validate", "artifacts"]).exit_code == 1
