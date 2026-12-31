"""The migration runner — registered, chained, idempotent (spec §3.B).

A migration is `(kind, from_version, to_version, fn)`; the runner reads each
artifact's stamp and applies the chain up to the kind's current version. Spec
§3.B also names a second, version-INDEPENDENT shape — a **repair**, guarded by
its own predicate and idempotent because applying it makes that predicate
false. 4.0.0's only registered migration is one of those (see
`test_migration_fr_version.py`), so both shapes are exercised here.

The tests build their own `MigrationRegistry` over synthetic kinds rather than
mutating the shipped one: a test that registered into `MIGRATIONS` would leak
into every other test in the session, and the shipped registry's content is
`test_migration_fr_version.py`'s subject, not this file's.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS, ArtifactKind, read_version
from fr.artifacts.runner import (
    MIGRATIONS,
    DuplicateMigrationError,
    MigrationChainError,
    MigrationRegistry,
    Repair,
    SchemaMigration,
    is_stale,
    plan_migrations,
    run_migrations,
)
from fr.version_floor import CEILING_VERSION

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]


# --- fixtures ------------------------------------------------------------
#
# The synthetic kind is the REAL plan kind with a moved `current_version`, so
# the stamp carrier under test is the shipped reader/writer pair rather than a
# test double that could agree with a broken runner.


def _registry(current_version: int = 3) -> MigrationRegistry:
    kind: ArtifactKind = replace(ARTIFACT_KINDS["plan"], current_version=current_version)
    return MigrationRegistry(kinds={kind.name: kind})


def _plan(root: Path, slug: str, *, version: int | None = 1, extra: str = "") -> Path:
    d = root / ARTIFACT_ROOT / "plans" / slug
    d.mkdir(parents=True, exist_ok=True)
    p = d / "_meta.yaml"
    head = "" if version is None else f"schema_version: {version}\n"
    p.write_text(f"{head}plan: {slug}\ntarget_repo: derio-net/super-fr\n{extra}")
    return p


def _archived_plan(root: Path, slug: str, *, version: int = 1) -> Path:
    d = root / ARTIFACT_ROOT / "implemented" / "plans" / slug
    d.mkdir(parents=True, exist_ok=True)
    p = d / "_meta.yaml"
    p.write_text(f"schema_version: {version}\nplan: {slug}\n")
    return p


def _freeze(path: Path) -> tuple[int, bytes]:
    """Pin an artifact's bytes AND mtime so `untouched` can mean untouched."""
    os.utime(path, (1_000_000, 1_000_000))
    return path.stat().st_mtime_ns, path.read_bytes()


def _unchanged(path: Path, before: tuple[int, bytes]) -> bool:
    return (path.stat().st_mtime_ns, path.read_bytes()) == before


def _append(marker: str):
    """A migration fn that appends a marker line — re-reading before writing."""

    def fn(path: Path) -> None:
        path.write_text(path.read_text() + f"{marker}: true\n")

    return fn


# --- Task 1: the chain ---------------------------------------------------


def test_the_chain_is_applied_up_to_the_kinds_current_version(tmp_path: Path) -> None:
    reg = _registry(current_version=3)
    order: list[str] = []
    reg.register(
        SchemaMigration("plan", 1, 2, lambda p: (order.append("1->2"), _append("one_two")(p))[1])
    )
    reg.register(
        SchemaMigration("plan", 2, 3, lambda p: (order.append("2->3"), _append("two_three")(p))[1])
    )
    meta = _plan(tmp_path, "a", version=1)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert order == ["1->2", "2->3"], "steps must run in order, low version first"
    assert read_version("plan", meta) == 3, "the runner stamps the artifact it migrated"
    body = yaml.safe_load(meta.read_text())
    assert body["one_two"] is True and body["two_three"] is True
    assert [(a.from_version, a.to_version) for a in report.applied] == [(1, 2), (2, 3)]
    assert report.failed == ()
    assert report.changed_paths == (meta,)


def test_an_artifact_already_current_is_untouched(tmp_path: Path) -> None:
    reg = _registry(current_version=2)
    called: list[Path] = []
    reg.register(SchemaMigration("plan", 1, 2, lambda p: called.append(p)))
    meta = _plan(tmp_path, "a", version=2)
    before = _freeze(meta)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert called == [], "a current artifact must not reach the migration fn at all"
    assert report.applied == ()
    assert _unchanged(meta, before), "no write, no mtime change"
    assert not is_stale(tmp_path, registry=reg)


def test_a_chain_with_a_gap_raises(tmp_path: Path) -> None:
    reg = _registry(current_version=4)
    reg.register(SchemaMigration("plan", 1, 2, _append("one_two")))
    reg.register(SchemaMigration("plan", 3, 4, _append("three_four")))  # 2 -> 3 missing
    meta = _plan(tmp_path, "a", version=1)
    before = _freeze(meta)

    with pytest.raises(MigrationChainError) as e:
        plan_migrations(tmp_path, registry=reg)

    assert "plan" in str(e.value) and "2" in str(e.value)
    assert _unchanged(meta, before), "a gap is a registry bug: write nothing, not part of it"
    with pytest.raises(MigrationChainError):
        run_migrations(tmp_path, dry_run=False, registry=reg)
    assert _unchanged(meta, before)


def test_rerunning_after_a_successful_migration_is_a_no_op(tmp_path: Path) -> None:
    reg = _registry(current_version=2)
    calls: list[Path] = []
    reg.register(SchemaMigration("plan", 1, 2, lambda p: (calls.append(p), _append("m")(p))[1]))
    meta = _plan(tmp_path, "a", version=1)

    first = run_migrations(tmp_path, dry_run=False, registry=reg)
    after_first = _freeze(meta)
    second = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert len(first.applied) == 1
    assert second.applied == () and second.failed == ()
    assert calls == [meta], "the stamp is the guard — the fn runs exactly once"
    assert _unchanged(meta, after_first)


def test_a_failing_migration_is_reported_without_aborting_the_others(tmp_path: Path) -> None:
    reg = _registry(current_version=2)

    def fn(path: Path) -> None:
        if path.parent.name == "boom":
            raise RuntimeError("migration exploded")
        _append("ok")(path)

    reg.register(SchemaMigration("plan", 1, 2, fn))
    bad = _plan(tmp_path, "boom", version=1)
    good = _plan(tmp_path, "zzz-fine", version=1)
    bad_before = _freeze(bad)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert _unchanged(bad, bad_before), "a raising migration leaves ITS artifact unmodified"
    assert [f.path for f in report.failed] == [bad]
    assert "migration exploded" in report.failed[0].error
    assert [a.path for a in report.applied] == [good], "one failure must not abort the rest"
    assert read_version("plan", good) == 2
    assert report.changed_paths == (good,)


def test_a_migration_that_raises_mid_write_is_not_stamped(tmp_path: Path) -> None:
    """The stamp is written by the runner AFTER the fn returns, never before.

    A stamp written first would mark a half-migrated artifact as current and
    make the damage permanent — the next run would skip it.
    """
    reg = _registry(current_version=2)

    def fn(path: Path) -> None:
        path.write_text(path.read_text() + "half: written\n")
        raise RuntimeError("died after a partial write")

    reg.register(SchemaMigration("plan", 1, 2, fn))
    meta = _plan(tmp_path, "a", version=1)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert len(report.failed) == 1
    assert read_version("plan", meta) == 1, "still stale, so the next run retries it"


def test_a_dry_run_writes_nothing_but_reports_the_plan(tmp_path: Path) -> None:
    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _append("m")))
    meta = _plan(tmp_path, "a", version=1)
    before = _freeze(meta)

    report = run_migrations(tmp_path, registry=reg)  # dry-run is the DEFAULT

    assert report.dry_run is True
    assert [a.path for a in report.applied] == [meta]
    assert _unchanged(meta, before), "dry-run by default, like every other fr mutation"


def test_archived_artifacts_are_never_migrated(tmp_path: Path) -> None:
    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _append("m")))
    archived = _archived_plan(tmp_path, "shipped", version=1)
    before = _freeze(archived)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert report.applied == () and report.failed == ()
    assert _unchanged(archived, before), "implemented/ records what shipped (spec §2)"


def test_an_artifact_newer_than_this_fr_is_left_alone(tmp_path: Path) -> None:
    """No downgrades (spec §2). The runner ignores it; Phase 7's validator judges it."""
    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _append("m")))
    meta = _plan(tmp_path, "a", version=9)
    before = _freeze(meta)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert report.applied == ()
    assert _unchanged(meta, before)


# --- Task 1: re-reading immediately before writing (spec §4) -------------


def test_a_migration_sees_a_concurrent_write_not_a_stale_parse(tmp_path: Path) -> None:
    """Spec §4 names an agent writing the same artifact concurrently as a real
    hazard. The fn must read the file itself, at apply time."""
    reg = _registry(current_version=2)
    _plan(tmp_path, "a", version=2)
    observed: list[str] = []

    def racer(path: Path) -> bool:
        # Stands in for an agent writing between planning and applying.
        path.write_text(path.read_text() + "written_by_an_agent: true\n")
        return True

    def fn(path: Path) -> None:
        observed.append(path.read_text())

    reg.register(Repair("plan", "sees-the-race", applies=racer, fn=fn))
    run_migrations(tmp_path, dry_run=False, registry=reg)

    assert observed and "written_by_an_agent" in observed[0]


def test_an_artifact_that_became_current_after_planning_is_skipped(tmp_path: Path) -> None:
    """The runner re-reads the stamp immediately before writing, so an artifact
    another process migrated in the meantime is not migrated twice."""
    reg = _registry(current_version=2)
    a = _plan(tmp_path, "a", version=1)
    b = _plan(tmp_path, "b", version=1)
    seen: list[Path] = []

    def fn(path: Path) -> None:
        seen.append(path)
        if path == a:
            # Simulates a concurrent fr finishing b while we work on a.
            b.write_text("schema_version: 2\nplan: b\nmigrated_elsewhere: true\n")
        _append("m")(path)

    reg.register(SchemaMigration("plan", 1, 2, fn))
    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert seen == [a], "b was already current by the time its turn came"
    assert [s.path for s in report.skipped] == [b]
    assert "migrated_elsewhere: true" in b.read_text()
    assert "m: true" not in b.read_text(), "no second application over another writer's work"


# --- Task 1: repairs are predicate-guarded, not stamp-guarded ------------


def test_a_repair_runs_without_moving_the_version_and_is_idempotent(tmp_path: Path) -> None:
    reg = _registry(current_version=2)
    calls: list[Path] = []

    def applies(path: Path) -> bool:
        return "repaired" not in path.read_text()

    def fn(path: Path) -> None:
        calls.append(path)
        path.write_text(path.read_text() + "repaired: true\n")

    reg.register(Repair("plan", "add-repaired", applies=applies, fn=fn))
    meta = _plan(tmp_path, "a", version=2)  # ALREADY current: a stamp guard would skip it

    first = run_migrations(tmp_path, dry_run=False, registry=reg)
    assert [a.path for a in first.applied] == [meta]
    assert first.applied[0].from_version is None, "a repair declares no version transition"
    assert first.applied[0].repair == "add-repaired"
    assert read_version("plan", meta) == 2, "a repair changes a constraint, not a shape"

    settled = _freeze(meta)
    second = run_migrations(tmp_path, dry_run=False, registry=reg)
    assert second.applied == ()
    assert calls == [meta], "applying it made its own predicate false"
    assert _unchanged(meta, settled)


def test_a_repair_whose_predicate_raises_is_reported_not_fatal(tmp_path: Path) -> None:
    reg = _registry(current_version=2)

    def applies(path: Path) -> bool:
        if path.parent.name == "boom":
            raise ValueError("cannot read this constraint")
        return True

    reg.register(Repair("plan", "r", applies=applies, fn=_append("r")))
    bad = _plan(tmp_path, "boom", version=2)
    good = _plan(tmp_path, "zzz-fine", version=2)
    bad_before = _freeze(bad)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert [f.path for f in report.failed] == [bad]
    assert "cannot read this constraint" in report.failed[0].error
    assert _unchanged(bad, bad_before)
    assert [a.path for a in report.applied] == [good]


def test_schema_migrations_run_before_repairs_on_the_same_artifact(tmp_path: Path) -> None:
    """A repair inspects the CURRENT shape, so the shape must be current first."""
    reg = _registry(current_version=2)
    order: list[str] = []
    reg.register(SchemaMigration("plan", 1, 2, lambda p: order.append("schema")))
    reg.register(Repair("plan", "r", applies=lambda p: True, fn=lambda p: order.append("repair")))
    _plan(tmp_path, "a", version=1)

    run_migrations(tmp_path, dry_run=False, registry=reg)

    assert order == ["schema", "repair"]


# --- Task 1: registration API -------------------------------------------


def test_registering_two_migrations_for_the_same_transition_raises() -> None:
    reg = _registry()
    reg.register(SchemaMigration("plan", 1, 2, _append("a")))
    with pytest.raises(DuplicateMigrationError):
        reg.register(SchemaMigration("plan", 1, 2, _append("b")))


def test_registering_two_repairs_with_the_same_name_raises() -> None:
    reg = _registry()
    reg.register(Repair("plan", "r", applies=lambda p: True, fn=_append("a")))
    with pytest.raises(DuplicateMigrationError):
        reg.register(Repair("plan", "r", applies=lambda p: True, fn=_append("b")))


def test_registering_for_an_unknown_kind_raises() -> None:
    from fr.artifacts.registry import UnknownArtifactKindError

    reg = _registry()
    with pytest.raises(UnknownArtifactKindError):
        reg.register(SchemaMigration("nonesuch", 1, 2, _append("a")))


def test_a_migration_that_does_not_move_the_version_forward_is_rejected() -> None:
    with pytest.raises(ValueError):
        SchemaMigration("plan", 2, 2, _append("a"))
    with pytest.raises(ValueError):
        SchemaMigration("plan", 3, 2, _append("a"))


def test_is_stale_short_circuits_and_agrees_with_the_plan(tmp_path: Path) -> None:
    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _append("m")))
    assert is_stale(tmp_path, registry=reg) is False
    _plan(tmp_path, "a", version=1)
    assert is_stale(tmp_path, registry=reg) is True
    assert len(plan_migrations(tmp_path, registry=reg)) == 1
    run_migrations(tmp_path, dry_run=False, registry=reg)
    assert is_stale(tmp_path, registry=reg) is False


# --- closing f-closed-world-models-reject-a-stamp ------------------------
#
# `RunState`, `Matrix` and `PlanMeta` are all `extra="forbid"`; stamping a LIVE
# file of those kinds makes it unparseable, and for the matrix that would take
# the `fr acceptance check` CI gate down. journal/matrix/spec are all
# registered at version 1 and an absent stamp already READS as 1, so a correct
# runner has no reason to write to them. Phase 1 left that as an assertion;
# these two tests are the proof.
#
# The `run` kind is the ONE exception, and it is the shape the framework was
# built to allow rather than a hole in it: it moved to version 2 with
# `StepRecord.answered_by`, and it may be stamped precisely because
# `RunState` gained an optional defaulted `schema_version` in the same PR
# (`.claude/rules/artifact-versioning.md`). So the run assertions below are
# "stamped, still parseable, body untouched" — not "never written to".
# The `matrix` kind joined it (spec 2026-09-28 §H, 1 -> 2 for `Row.verify`),
# on the same terms: `Matrix` gained `schema_version` in the same change.


def _seed_closed_world(root: Path) -> dict[str, Path]:
    paths: dict[str, Path] = {}
    run = root / ARTIFACT_ROOT / "runs" / "r1.yaml"
    run.parent.mkdir(parents=True)
    run.write_text(
        "run: r1\nworkflow: fr-goal@1\nbranch: b\nstarted: '2026-08-30T00:00:00'\n"
        "cursor: spec\nsteps:\n  spec:\n    state: pending\n"
    )
    paths["run"] = run
    matrix = root / "docs" / "acceptance" / "matrix.yaml"
    matrix.parent.mkdir(parents=True)
    matrix.write_text("org: derio-net\nrepo: super-fr\nrows:\n")
    paths["matrix"] = matrix
    journal = root / ARTIFACT_ROOT / "journals" / "plans" / "j.md"
    journal.parent.mkdir(parents=True)
    journal.write_text("<!-- fr:journal kind=discovery scope=plan id=d created=2026-08-30 -->\n")
    paths["journal"] = journal
    spec = root / ARTIFACT_ROOT / "specs" / "s-design.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("# A spec\n\n## Implementation Plans\n")
    paths["spec"] = spec
    paths["plan"] = _plan(
        root, "live", version=2, extra=f"fr_version: '>=4.0.0,<{CEILING_VERSION}'\n"
    )
    return paths


def test_the_shipped_runner_never_writes_to_a_closed_world_artifact(tmp_path: Path) -> None:
    from fr.run.model import parse_run_state

    paths = _seed_closed_world(tmp_path)
    frozen = {name: _freeze(p) for name, p in paths.items()}

    report = run_migrations(tmp_path, dry_run=False)  # the SHIPPED registry

    assert report.failed == ()
    for name, p in paths.items():
        if name in ("run", "matrix", "journal", "spec"):
            continue  # stamped on purpose — see the block comment above
        assert _unchanged(p, frozen[name]), f"the runner wrote to a {name} artifact"
    # The spec moved 1 -> 2 (spec 2026-11-26-spec-requirements-table R4): a spec
    # with no `## Requirements` section is only stamped, its body untouched.
    assert (
        paths["spec"].read_text() == "---\nfr_schema: 4\n---\n# A spec\n\n## Implementation Plans\n"
    )
    # The journal moved 1 -> 2 (spec 2026-10-11-debt-engine §E) and 2 -> 3
    # (spec 2026-10-22-fr-ops §D) and 3 -> 4 (spec 2026-11-12-review-lenses §3.B)
    # and 4 -> 5 (spec 2026-11-29-epics-architect R5) and 5 -> 6 (spec
    # 2026-12-09-gates-and-queue R29b, no old gate name here) and 6 -> 7 (spec
    # 2026-12-batch-review-convergence R16) and 7 -> 8 (spec 2026-12-batch-premerge-ops-coverage):
    # a stamp line is prepended, and nothing else of the body moves.
    assert paths["journal"].read_text() == (
        "<!-- fr:journal-schema=8 -->\n"
        "<!-- fr:journal kind=discovery scope=plan id=d created=2026-08-30 -->\n"
    )
    # And the closed-world models still parse — the failure mode the finding
    # named. For the run cursor this is now the load-bearing assertion: it WAS
    # written to, and it must still parse afterwards.
    parse_run_state(paths["run"].read_text())
    # The matrix kind is retired (spec 2026-11-04-repo-feature-settings R19): an
    # empty matrix is split into no fragment at all and deleted.
    assert not paths["matrix"].exists()
    assert not (tmp_path / "docs" / "acceptance" / "features").exists()


def test_the_shipped_registry_registers_nothing_for_the_version_one_kinds() -> None:
    # matrix moved off 1 (spec 2026-09-28-requirements-traceability-design.md §H);
    # journal moved off 1 (spec 2026-10-11-debt-engine-design.md §E); spec moved
    # off 1 (spec 2026-11-26-spec-requirements-table R4).
    for name, kind in ARTIFACT_KINDS.items():
        if kind.current_version != 1:
            continue
        assert MIGRATIONS.schema_migrations(name) == (), (
            f"{name} is at current_version=1; a schema migration for it would make the "
            f"runner stamp a live file whose model is extra='forbid'"
        )


def test_the_usage_kind_is_reachable_from_version_one() -> None:
    """usage moved 1 -> 2 (cost-evidence spec §C) and 2 -> 3 (super-fr#2288):
    the chain names every hop."""
    chain = MIGRATIONS.chain("usage", 1)
    assert chain[-1].to_version == ARTIFACT_KINDS["usage"].current_version == 3
    assert [m.to_version for m in chain] == [2, 3]
    assert [m.from_version for m in chain] == [1, 2]


def test_the_run_kind_is_reachable_from_version_one() -> None:
    """The other half of the rule for the kind this PR moved: a bump with no
    migration off 1 strands every cursor written before it.

    Asserted for `run` and not generalised over `ARTIFACT_KINDS`, because
    `plan` is at version 2 with no *framework* migration on purpose — a v1
    plan is a single `.md`, and `fr migrate v1-to-v2` rewrites it into a
    folder. Generalising here would assert an invariant this repo does not
    hold and never claimed to."""
    chain = MIGRATIONS.chain("run", 1)
    assert chain, "the run kind moved past version 1 with no migration off it"
    assert chain[-1].to_version == ARTIFACT_KINDS["run"].current_version


def test_this_repos_own_artifacts_plan_only_safe_actions() -> None:
    """The runner against super-fr itself: nothing archived, nothing closed-world.
    The only live actions it may plan are plan repairs and the spec 1 -> 2 rewrite.

    Deliberately NOT an assertion on how many plans need migrating — 38 of the
    39 `<4.0.0` ceilings here are archived and excluded, so a count would be
    measuring the archive the runner must never touch.
    """
    actions = plan_migrations(REPO_ROOT)
    for a in actions:
        if "implemented" in a.path.relative_to(REPO_ROOT).parts:
            # The one archive-reaching repair (spec 2026-11-12-remove-vk-compat R11).
            assert a.repair == "drop-vk-version", a
            continue
        if a.kind == "spec":
            # A live spec merged from a branch cut before the spec kind moved 1 -> 2
            # (spec 2026-11-26-spec-requirements-table R4) is due its rewrite until
            # `fr migrate artifacts --yes` runs here. Safe: a spec has no closed-world
            # model, and the rewrite round-trips its requirements (R5).
            assert (a.from_version, a.to_version) == (1, 2), a
            continue
        assert a.kind == "plan", f"only plans and specs have a live migration, got {a.kind}"
        assert a.from_version is None, "a plan's only live migration is a repair, not a bump"


# --- review r4-f3 / r4-f4 / r4-f7 / r4-f8 --------------------------------
#
# Four failures of the same shape: a DATA problem escaping as something else.
# A chain gap over an artifact that never declared a version is not a registry
# bug, an artifact the runner cannot inspect is not "current", a stamp that
# does not move is not progress, and one failure is not two.


def _unstamped_plan(root: Path, slug: str, body: str) -> Path:
    """A `_meta.yaml` carrying no `schema_version` at all — reads as version 1."""
    d = root / ARTIFACT_ROOT / "plans" / slug
    d.mkdir(parents=True, exist_ok=True)
    p = d / "_meta.yaml"
    p.write_text(body)
    return p


def test_a_chain_gap_over_an_unstamped_artifact_is_that_artifacts_failure(
    tmp_path: Path,
) -> None:
    """r4-f3. `plan` sits at `current_version=2` with no registered schema
    migration, so *any* `_meta.yaml` that reads as version 1 hit
    `MigrationChainError` — which escaped `is_stale` into the CLI-entry gate
    and turned one empty file into exit 2 for every `fr` command.

    A gap is a registry bug only when the version came from a real stamp. An
    ABSENT stamp is a data problem, and invariant 3 says one artifact's failure
    is one artifact's failure.
    """
    reg = _registry(current_version=2)  # nothing registered: every 1 is a gap
    empty = _unstamped_plan(tmp_path, "a-empty", "")
    truncated = _unstamped_plan(tmp_path, "b-truncated", "plan: b-truncated\ntarget_re")
    fine = _plan(tmp_path, "c-fine", version=2)
    empty_before, truncated_before = _freeze(empty), _freeze(truncated)

    actions = plan_migrations(tmp_path, registry=reg)  # must not raise
    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert actions == (), "an artifact fr cannot move has nothing PLANNED for it"
    assert sorted(f.path for f in report.failed) == [empty, truncated]
    for failure in report.failed:
        assert failure.kind == "plan"
        assert "version" in failure.error
    assert _unchanged(empty, empty_before) and _unchanged(truncated, truncated_before)
    assert report.applied == (), "the healthy artifact was already current"
    assert read_version("plan", fine) == 2


def test_a_chain_gap_over_a_stamped_artifact_still_raises(tmp_path: Path) -> None:
    """The other half of r4-f3: the discriminator is where the version came
    from. A file that declares `schema_version: 1` and has no migration off it
    IS a registry gap, and stays loud."""
    reg = _registry(current_version=2)
    _plan(tmp_path, "a", version=1)

    with pytest.raises(MigrationChainError):
        plan_migrations(tmp_path, registry=reg)


def test_is_stale_says_yes_when_an_artifact_cannot_even_be_inspected(tmp_path: Path) -> None:
    """r4-f4. `is_stale` discarded `_actions_for`'s failures, so an unreadable
    stamp or a raising repair predicate produced a `FailedAction`, no
    `PlannedAction`, and a cheerful "nothing is stale" — the CLI-entry gate
    then ran the command over exactly the tree it promises to refuse."""
    reg = _registry(current_version=2)
    reg.register(Repair("plan", "boom", applies=_raises, fn=lambda p: None))
    _plan(tmp_path, "a", version=2)

    assert is_stale(tmp_path, registry=reg), "a tree fr cannot inspect is not known-current"


def _raises(path: Path) -> bool:
    raise ValueError("cannot read this constraint")


def test_is_stale_says_yes_for_an_unreadable_stamp(tmp_path: Path) -> None:
    """The same hole reached through the stamp reader rather than a predicate."""
    reg = _registry(current_version=2)
    _unstamped_plan(tmp_path, "a", "schema_version: two\nplan: a\n")

    assert is_stale(tmp_path, registry=reg)


def test_a_stamp_that_does_not_move_fails_loudly_instead_of_looping(tmp_path: Path) -> None:
    """r4-f7. `_read_yaml_stamp` parses with `yaml.safe_load` (duplicate
    top-level key -> the LAST wins) while `_yaml_write_key` rewrites the FIRST
    match. A schema migration over such a file re-read the same version
    forever: `while True` with no progress and no error."""
    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _append("m")))
    meta = _unstamped_plan(
        tmp_path, "dup", "schema_version: 2\nplan: dup\ntarget_repo: x\nschema_version: 1\n"
    )

    report = run_migrations(tmp_path, dry_run=False, registry=reg)  # must terminate

    assert [f.path for f in report.failed] == [meta]
    assert "2" in report.failed[0].error
    assert report.applied == (), "a step whose stamp did not take is not an applied step"


def test_one_failure_is_reported_once_not_twice(tmp_path: Path) -> None:
    """r4-f8. Planning recorded the raising predicate, then `_apply_to_one`
    re-evaluated it and appended an identical `FailedAction`. The operator saw
    the same problem twice and `len(report.failed)` over-counted in the exit
    messages the gate and `fr migrate artifacts` print."""
    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _append("m")))
    reg.register(Repair("plan", "boom", applies=_raises, fn=lambda p: None))
    meta = _plan(tmp_path, "a", version=1)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert len(report.failed) == 1, [f.error for f in report.failed]
    assert report.failed[0].path == meta
    assert [a.path for a in report.applied] == [meta], "the schema step still ran"


# --- the run kind's 2 → 3 bump (dispatch-holder-identity, spec §4.D) -------
#
# `StepRecord.dispatch` is a shape change on the same `extra="forbid"` model
# the 1→2 bump above already exercised, so these mirror that block's shape:
# the registry moved, a migration reaches version 3 from EVERY earlier
# version (including straight from 1, since a v1 cursor may never have been
# migrated), and the migration is stamp-only.


def test_the_run_kind_is_reachable_all_the_way_from_version_one() -> None:
    """Every registered migration is on ONE chain, in order — EVERY hop named.

    The numbering here has history worth keeping: gh#506's telemetry migration
    and gh#508's dispatch-holder migration were BOTH written as 2 -> 3, on
    parallel branches, neither aware of the other. A kind has exactly one
    linear history, so the one that merged second stacked to 3 -> 4. And it
    happened AGAIN on the branch that added 4 -> 5: two different
    `schema_version: 3`s existed for an afternoon. Nothing detects the
    collision — this assertion on the full chain is the only guard this repo
    has, which is why it names every hop rather than just the endpoint
    (spec `2026-09-20-unit-record-unification-design.md` §4.F, §8).
    """
    chain = MIGRATIONS.chain("run", 1)
    assert chain, "no registered migration chain carries a v1 run cursor forward"
    assert chain[-1].to_version == ARTIFACT_KINDS["run"].current_version
    assert [m.to_version for m in chain] == list(range(2, 16)), (
        "the chain must pass through 2 (gate provenance), 3 (telemetry), 4 (dispatch "
        "holder), 5 (one record per unit), 6 (main-session usage), 7 (usage moved "
        "out of the cursor), 8 (who drives the run) and 9 (tier and bound model on "
        "the attempt) and 10 (the fr version a run started under) on its way to 11 "
        "(the run's issue and PR), then 12 (explicit merge target) and 13 (the harness omp) "
        "and 14 (solo controls) and 15 (fix checks) — every hop is registered"
    )
    assert [m.from_version for m in chain] == list(range(1, ARTIFACT_KINDS["run"].current_version))


def test_migrating_a_v2_run_cursor_stamps_it_current_and_rewrites_no_body(
    tmp_path: Path,
) -> None:
    """A v2 cursor rides the WHOLE chain, and every hop is stamp-only — so the
    body is byte-identical at the end whatever `current_version` happens to be."""
    path = tmp_path / ARTIFACT_ROOT / "runs" / "r1.yaml"
    path.parent.mkdir(parents=True)
    text = (
        "schema_version: 2\nrun: r1\nworkflow: fr-goal@1\nbranch: b\n"
        "started: '2026-09-20T09:00:00Z'\ncursor: implement\n"
        "steps:\n  implement:\n    state: running\n"
    )
    path.write_text(text)

    report = run_migrations(tmp_path, dry_run=False)

    assert report.ok, report.failed
    assert path in report.changed_paths
    after = path.read_text()
    assert ARTIFACT_KINDS["run"].read_version(path) == ARTIFACT_KINDS["run"].current_version
    stripped = "\n".join(
        line for line in after.splitlines() if not line.startswith("schema_version:")
    )
    before_stripped = "\n".join(
        line for line in text.splitlines() if not line.startswith("schema_version:")
    )
    assert stripped.strip() == before_stripped.strip()


def test_the_dispatch_holder_migration_refuses_an_unreadable_cursor_and_migrates_the_rest(
    tmp_path: Path,
) -> None:
    runs = tmp_path / ARTIFACT_ROOT / "runs"
    runs.mkdir(parents=True)
    broken = runs / "broken.yaml"
    broken.write_text("schema_version: 2\nrun: broken\ncursor: a\n")  # missing required fields
    healthy = runs / "healthy.yaml"
    healthy.write_text(
        "schema_version: 2\nrun: healthy\nworkflow: fr-goal@1\nbranch: b\n"
        "started: '2026-09-20T09:00:00Z'\ncursor: a\nsteps:\n  a:\n    state: pending\n"
    )

    report = run_migrations(tmp_path, dry_run=False)

    assert [f.path for f in report.failed] == [broken]
    assert ARTIFACT_KINDS["run"].read_version(broken) == 2, "left unstamped, retried next run"
    assert ARTIFACT_KINDS["run"].read_version(healthy) == ARTIFACT_KINDS["run"].current_version


# --- the run kind's 4 → 5 bump: the first BODY-REWRITING run migration ------
#
# Spec `2026-09-20-unit-record-unification-design.md` §4.F. Every earlier hop
# was stamp-only and validated with the LIVE model; 4 -> 5 removes `items`,
# `dispatch` and `accounting` from an `extra="forbid"` model, so a chain that
# kept doing that would refuse every older cursor at its FIRST hop. These run
# the shipped registry over the CAPTURED cursors of
# `tests/fixtures/run_cursors/` — real files fr wrote — and nothing typed.

RUN_CURSORS = REPO_ROOT / "tests" / "fixtures" / "run_cursors"
MEASURED_V3 = "v3/2026-09-20-feat-bounded-executor-handoff.yaml"


def _captured_cursors() -> list[str]:
    found = sorted(str(p.relative_to(RUN_CURSORS)) for p in RUN_CURSORS.glob("v*/*.yaml"))
    assert found, "no captured cursors — the glob is wrong, not the fixtures"
    return found


def _install(root: Path, name: str, *, text: str | None = None) -> Path:
    """Copy the captured cursor `name` into `root`'s live runs directory."""
    dest = root / ARTIFACT_ROOT / "runs" / Path(name).name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes((RUN_CURSORS / name).read_bytes() if text is None else text.encode())
    return dest


def test_the_captures_span_every_version_the_chain_starts_from() -> None:
    """The parametrised test below proves nothing about a version it never
    sees, so the population is asserted rather than assumed."""
    assert {name.split("/")[0] for name in _captured_cursors()} == {
        "v1",
        "v2",
        "v3",
        "v4",
        "v5",
        "v6",
    }


@pytest.mark.parametrize("name", _captured_cursors())
def test_every_captured_cursor_migrates_all_the_way_to_current(tmp_path: Path, name: str) -> None:
    """A real v1, v2, v3 and v4 cursor each arrive at the current version, in
    the v5 shape, readable by the LIVE model and structurally valid.

    This is the test the legacy reader exists for: with the hops still
    validating against the live model, every file carrying `items` fails here
    at its first hop."""
    from fr.artifacts.structure import validate_run
    from fr.run.model import parse_run_state

    path = _install(tmp_path, name)
    started_at = ARTIFACT_KINDS["run"].read_version(path)

    report = run_migrations(tmp_path, dry_run=False)

    assert report.ok, [(f.path.name, f.error) for f in report.failed]
    kind = ARTIFACT_KINDS["run"]
    assert kind.read_version(path) == kind.current_version
    hops = [(a.from_version, a.to_version) for a in report.applied if a.path == path]
    assert hops == [(v, v + 1) for v in range(started_at, kind.current_version)], (
        "every hop, in order, once"
    )

    state = parse_run_state(path.read_text())
    assert state.schema_version == kind.current_version
    raw = yaml.safe_load(path.read_text())
    assert "accounting" not in raw
    assert all("items" not in r and "dispatch" not in r for r in raw["steps"].values())
    assert validate_run(path) == []


def test_a_cursor_with_a_partial_measurement_is_left_byte_identical_while_the_rest_migrate(
    tmp_path: Path,
) -> None:
    """§4.F's stated edge, induced from a capture (no real cursor carries one:
    gh#514's validator already calls it invalid). ONE figure is deleted from a
    real measured cursor; that cursor's failure is its own, the others still
    migrate, and its bytes AND mtime are exactly what they were."""
    text = (RUN_CURSORS / MEASURED_V3).read_text()
    lines = text.splitlines(keepends=True)
    doomed = [i for i, line in enumerate(lines) if line.strip().startswith("output_tokens:")]
    assert doomed, "the capture carries no measurement — wrong fixture, not a pass"
    del lines[doomed[0]]
    partial = _install(tmp_path, "v3/partial.yaml", text="".join(lines))
    healthy = [_install(tmp_path, n) for n in _captured_cursors() if n != MEASURED_V3]

    report = run_migrations(tmp_path, dry_run=False)

    assert [f.path for f in report.failed] == [partial]
    assert "output_tokens" in report.failed[0].error, "the refusal names the missing field"
    # Left at 4, not at 3: the stamp-only hops 3 -> 4 are honest about a file
    # they can read. What matters is the BODY — no half-written v5 shape.
    raw = yaml.safe_load(partial.read_text())
    assert "accounting" in raw and all("units" not in r for r in raw["steps"].values())
    assert ARTIFACT_KINDS["run"].read_version(partial) < 5
    for path in healthy:
        assert ARTIFACT_KINDS["run"].read_version(path) == ARTIFACT_KINDS["run"].current_version, (
            path.name
        )

    # And run on its own, where no earlier hop touches the stamp, the refusal
    # leaves the file BYTE-identical — bytes and mtime.
    alone = tmp_path / "alone"
    v4_text = "".join(lines).replace("schema_version: 3", "schema_version: 4", 1)
    assert v4_text != "".join(lines), "the capture's stamp line moved — fix the test"
    lone = _install(alone, "v4/partial.yaml", text=v4_text)
    frozen = _freeze(lone)
    lone_report = run_migrations(alone, dry_run=False)
    assert [f.path for f in lone_report.failed] == [lone]
    assert _unchanged(lone, frozen)


# --- companion paths (phase-2 review p2-r26) -------------------------------


def _writes_companion(companion: Path):
    def fn(path: Path) -> list[Path]:
        companion.parent.mkdir(parents=True, exist_ok=True)
        companion.write_text("moved: true\n")
        path.write_text(path.read_text() + "moved_out: true\n")
        return [companion]

    return fn


def test_a_migration_declares_its_companion_paths_so_the_veto_checks_them(
    tmp_path: Path,
) -> None:
    """A companion the operator is editing is held back exactly like the
    artifact itself: nothing is written, the artifact is that path's failure."""
    reg = _registry(current_version=2)
    companion = tmp_path / ARTIFACT_ROOT / "usage" / "a.yaml"
    companion.parent.mkdir(parents=True)
    companion.write_text("mine: editing\n")
    reg.register(
        SchemaMigration(
            "plan", 1, 2, _writes_companion(companion), companions=lambda p: [companion]
        )
    )
    meta = _plan(tmp_path, "a", version=1)
    before = _freeze(meta)

    def veto(path: Path) -> str | None:
        return "has uncommitted changes" if path == companion else None

    report = run_migrations(tmp_path, dry_run=False, registry=reg, veto=veto)

    assert [f.path for f in report.failed] == [meta]
    assert "a.yaml" in report.failed[0].error and "uncommitted" in report.failed[0].error
    assert _unchanged(meta, before)
    assert companion.read_text() == "mine: editing\n"
    assert report.applied == ()


def test_a_stamp_failure_after_a_companion_write_reports_the_companion(tmp_path: Path) -> None:
    """The body and companion were written, the stamp did not take: the
    failure names what landed, so it is never an unseen uncommitted file."""
    reg = _registry(current_version=2)
    companion = tmp_path / ARTIFACT_ROOT / "usage" / "a.yaml"
    reg.register(SchemaMigration("plan", 1, 2, _writes_companion(companion)))
    meta = _unstamped_plan(
        tmp_path, "dup", "schema_version: 2\nplan: dup\ntarget_repo: x\nschema_version: 1\n"
    )

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert [f.path for f in report.failed] == [meta]
    assert report.failed[0].also_wrote == (companion,)


def test_a_stamp_write_that_raises_is_that_artifacts_failure_not_the_runs(
    tmp_path: Path,
) -> None:
    reg = _registry(current_version=2)
    companion = tmp_path / ARTIFACT_ROOT / "usage" / "a.yaml"
    kind = reg.kinds["plan"]

    def boom(path: Path, version: int) -> None:
        raise OSError("disk full")

    reg.kinds["plan"] = replace(kind, write_version=boom)  # type: ignore[index]
    reg.register(SchemaMigration("plan", 1, 2, _writes_companion(companion)))
    meta = _plan(tmp_path, "a", version=1)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert [f.path for f in report.failed] == [meta]
    assert "disk full" in report.failed[0].error
    assert report.failed[0].also_wrote == (companion,)


# --- a retiring step (spec 2026-11-04-repo-feature-settings R19) ---------
#
# The runner stamps the path it migrated once `fn` returns, so a migration could
# never delete its own artifact. A `retires=True` step is the kind's last hop:
# its `fn` deletes the artifact (and returns what it wrote instead), and the
# runner writes no stamp, records the removal, and checks the path is gone.


def _retiring(companion: Path, *, delete: bool = True):
    def fn(path: Path) -> list[Path]:
        companion.parent.mkdir(parents=True, exist_ok=True)
        companion.write_text("moved\n")
        if delete:
            path.unlink()
        return [companion]

    return fn


def test_a_retiring_step_deletes_its_artifact_and_writes_no_stamp(tmp_path: Path) -> None:
    reg = _registry(current_version=2)
    companion = tmp_path / "docs" / "moved.yaml"
    reg.register(SchemaMigration("plan", 1, 2, _retiring(companion), retires=True))
    meta = _plan(tmp_path, "a", version=1)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert report.ok, report.failed
    assert not meta.exists()
    (action,) = report.applied
    assert action.removed == (meta,)
    assert action.also_wrote == (companion,)
    assert set(report.changed_paths) == {meta, companion}


def test_a_retiring_step_whose_artifact_survives_fails_and_stamps_nothing(
    tmp_path: Path,
) -> None:
    reg = _registry(current_version=2)
    companion = tmp_path / "docs" / "moved.yaml"
    reg.register(SchemaMigration("plan", 1, 2, _retiring(companion, delete=False), retires=True))
    meta = _plan(tmp_path, "a", version=1)

    report = run_migrations(tmp_path, dry_run=False, registry=reg)

    assert not report.applied
    (failure,) = report.failed
    assert "still exists" in failure.error
    assert failure.also_wrote == (companion,)
    assert read_version("plan", meta) == 1


def test_a_retiring_step_that_is_not_the_last_hop_is_a_registry_error() -> None:
    reg = _registry(current_version=3)
    with pytest.raises(ValueError, match="last hop"):
        reg.register(SchemaMigration("plan", 1, 2, lambda p: None, retires=True))
    reg = _registry(current_version=3)
    reg.register(SchemaMigration("plan", 2, 3, lambda p: None, retires=True))
    with pytest.raises(ValueError, match="retires"):
        reg.register(SchemaMigration("plan", 3, 4, lambda p: None))


def test_a_file_of_a_retired_kind_is_stale_even_at_its_last_version(tmp_path: Path) -> None:
    kind = replace(ARTIFACT_KINDS["plan"], current_version=2, retired=True)
    reg = MigrationRegistry(kinds={kind.name: kind})
    _plan(tmp_path, "a", version=2)

    assert is_stale(tmp_path, registry=reg)


def test_a_file_of_a_retired_kind_fails_validation_naming_the_migration(tmp_path: Path) -> None:
    from fr.artifacts.validate import validate_artifact

    kind = replace(ARTIFACT_KINDS["plan"], current_version=2, retired=True)
    meta = _plan(tmp_path, "a", version=2)

    (issue,) = validate_artifact(kind, meta)
    assert "retired kind: run fr migrate artifacts --yes" in issue.message


def test_every_shipped_schema_migration_but_the_matrix_split_keeps_stamping() -> None:
    """The retiring flag is new; every hop that existed before it is unchanged."""
    retiring = [
        (m.kind, m.from_version, m.to_version)
        for name in ARTIFACT_KINDS
        for m in MIGRATIONS.schema_migrations(name)
        if m.retires
    ]
    assert retiring == [("matrix", 5, 6)]
    assert [k for k, kind in ARTIFACT_KINDS.items() if kind.retired] == ["matrix"]


# --- wave-merge-queue R16: a per-file run (`only`) -----------------------


def test_only_migrates_the_named_files_and_leaves_a_second_stale_one_as_it_was(
    tmp_path: Path,
) -> None:
    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _append("moved")))
    named = _plan(tmp_path, "a", version=1)
    other = _plan(tmp_path, "b", version=1)
    before = _freeze(other)

    report = run_migrations(tmp_path, dry_run=False, registry=reg, only=[named])

    assert report.ok and report.changed_paths == (named,)
    assert read_version("plan", named) == 2
    assert _unchanged(other, before) and read_version("plan", other) == 1


def test_only_a_dry_run_names_just_the_named_files(tmp_path: Path) -> None:
    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _append("moved")))
    named = _plan(tmp_path, "a", version=1)
    _plan(tmp_path, "b", version=1)
    report = run_migrations(tmp_path, dry_run=True, registry=reg, only=[named])
    assert [a.path for a in report.applied] == [named]


def test_only_refuses_a_retiring_hop_before_writing_anything(tmp_path: Path) -> None:
    from fr.artifacts.runner import PartialMigrationError

    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _retiring(tmp_path / "moved.yaml"), retires=True))
    meta = _plan(tmp_path, "a", version=1)
    before = _freeze(meta)
    with pytest.raises(PartialMigrationError, match="not per file"):
        run_migrations(tmp_path, dry_run=False, registry=reg, only=[meta])
    assert _unchanged(meta, before) and not (tmp_path / "moved.yaml").exists()


def test_only_refuses_a_file_that_is_no_live_artifact(tmp_path: Path) -> None:
    from fr.artifacts.runner import PartialMigrationError

    reg = _registry(current_version=2)
    reg.register(SchemaMigration("plan", 1, 2, _append("moved")))
    archived = _archived_plan(tmp_path, "old")
    live = _plan(tmp_path, "a", version=1)
    before = _freeze(live)
    with pytest.raises(PartialMigrationError, match="not a live artifact"):
        run_migrations(tmp_path, dry_run=False, registry=reg, only=[live, archived])
    assert _unchanged(live, before)


def test_only_reads_none_of_the_archive_repairs(tmp_path: Path) -> None:
    reg = _registry(current_version=1)
    named = _plan(tmp_path, "a", version=1)
    report = run_migrations(tmp_path, dry_run=False, registry=reg, only=[named])
    assert report.applied == () and report.unrepairable == ()
