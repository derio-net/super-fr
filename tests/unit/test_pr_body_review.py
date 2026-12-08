"""The PR body shows the spec a reviewer cannot diff (spec
2026-12-03-metadata-off-product-branch R17, R18): `## Requirements` (the spec's table, whole,
collapsed), `## Test Plan` (collapsed) and `## Plan` (each phase's title and state), each
ending with a link to its file at the commit `deliver` pushed. Under a size limit the table
stays and every other section is cut to its link. `deliver` refuses a live body lacking
`## Requirements`."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from fr._hosts import blob_url
from fr.cli import app
from fr.record.pr_body import (
    BODY_SIZE_LIMIT,
    HEADING_PLAN,
    HEADING_REQUIREMENTS,
    HEADING_TEST_PLAN,
    REQUIRED_SECTIONS,
    missing_sections,
    render_pr_body,
)
from typer.testing import CliRunner

from tests.unit.lens_repo import lens_repo
from tests.unit.test_placement_merged import Product, _home, quiet

pytestmark = pytest.mark.own_artifacts

__all__ = ["_home", "quiet"]

SPEC_REL = "docs/superpowers/specs/2026-12-01-gizmos-design.md"
PLAN_REL = "docs/superpowers/plans/2026-12-01-gizmos"
TABLE = (
    "| ID | Requirement |\n"
    "|----|-------------|\n"
    "| R1 | A widget spins. |\n"
    "| R2 | A widget stops, `or` not. |\n"
)
SPEC = (
    "# Widgets\n\n## Requirements\n\n"
    + TABLE
    + "\n## Test Plan\n\n1. Spin a widget.\n2. Stop it.\n\n## Verification\n\nstrategy: candidate\n"
)
PHASES = (
    "- number: 1\n  title: Spin\n  tier: standard\n  skeleton: true\n"
    "  tasks:\n    - number: 1\n      title: t\n"
    "      steps:\n        - id: P1.T1.S1\n          text: s\n"
    "- number: 2\n  title: Stop\n  tier: standard\n  skeleton: true\n"
    "  tasks:\n    - number: 1\n      title: t\n"
    "      steps:\n        - id: P2.T1.S1\n          text: s\n"
)


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _pushed(root: Path) -> None:
    """Stand in for `fr push`: every local branch gets its remote-tracking ref."""
    heads = _git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()
    for b in heads:
        _git(root, "update-ref", f"refs/remotes/origin/{b}", b)


def _state(spec: str | None = SPEC_REL, plan: str | None = PLAN_REL) -> SimpleNamespace:
    emitted = {k: v for k, v in (("spec", spec), ("plan", plan)) if v is not None}
    steps = {"brainstorm": SimpleNamespace(emitted=emitted, units=None)}
    return SimpleNamespace(run="r1", steps=steps, workflow="fr-goal@1", base_branch="main")


def _write(root: Path, spec: str | None = SPEC, *, plan: bool = True) -> None:
    if spec is not None:
        (root / SPEC_REL).parent.mkdir(parents=True, exist_ok=True)
        (root / SPEC_REL).write_text(spec)
    if plan:
        (root / "phases.yaml").write_text(PHASES)
        out = CliRunner().invoke(
            app,
            ["plan", "create", "--slug", "2026-12-01-gizmos", "--target-repo", "derio-net/own",
             "--phases-file", str(root / "phases.yaml")],
        )  # fmt: skip
        assert out.exit_code == 0, out.output
        (root / "phases.yaml").unlink()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = lens_repo(tmp_path)
    _git(root, "remote", "set-url", "origin", "https://github.com/example-org/widgets.git")
    (root / "docs" / "superpowers" / "plans").mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(root)
    _write(root)
    _pushed(root)
    return root


def _section(body: str, heading: str) -> str:
    return body.split(heading + "\n", 1)[1].split("\n## ", 1)[0]


# --- the link, per host ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("backend", "expect"),
    [
        ("github", "https://example.test/org/proj/blob/abc123/a/b%20c.md"),
        ("gitlab", "https://example.test/org/proj/-/blob/abc123/a/b%20c.md"),
        ("gitea", "https://example.test/org/proj/src/commit/abc123/a/b%20c.md"),
    ],
)
def test_blob_url_pins_the_file_at_the_commit_for_each_host(
    backend: str, expect: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import fr._hosts as hosts

    monkeypatch.setattr(hosts, "origin_hostname", lambda _r: "example.test")
    monkeypatch.setattr(hosts, "origin_slug", lambda _r: "org/proj")
    monkeypatch.setattr(hosts, "detect_backend", lambda _r: backend)
    assert blob_url(tmp_path, "abc123", "a/b c.md") == expect


def test_blob_url_is_none_when_the_origin_cannot_be_read(tmp_path: Path) -> None:
    assert blob_url(tmp_path, "abc123", "a.md") is None


# --- under repo -------------------------------------------------------------------------


def test_the_three_sections_are_required_and_requirements_leads() -> None:
    assert REQUIRED_SECTIONS[0] == HEADING_REQUIREMENTS == "## Requirements"
    assert HEADING_TEST_PLAN not in REQUIRED_SECTIONS and HEADING_PLAN not in REQUIRED_SECTIONS
    assert HEADING_REQUIREMENTS in missing_sections("## Findings\n")


def test_requirements_hold_the_table_verbatim_in_a_collapsed_block(repo: Path) -> None:
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    section = _section(body, HEADING_REQUIREMENTS)
    assert section.lstrip().startswith("<details>")
    assert "</details>" in section
    assert TABLE.rstrip("\n") in section


def test_each_section_ends_with_a_link_at_the_pushed_commit(repo: Path) -> None:
    sha = _git(repo, "rev-parse", "HEAD")
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    base = f"https://github.com/example-org/widgets/blob/{sha}"
    for heading, rel in (
        (HEADING_REQUIREMENTS, SPEC_REL),
        (HEADING_TEST_PLAN, SPEC_REL),
        (HEADING_PLAN, f"{PLAN_REL}/_meta.yaml"),
    ):
        last = _section(body, heading).rstrip().splitlines()[-1]
        assert f"{base}/{rel}" in last, (heading, last)


def test_the_test_plan_is_collapsed_and_the_plan_lists_each_phase_with_its_state(
    repo: Path,
) -> None:
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    assert _section(body, HEADING_TEST_PLAN).lstrip().startswith("<details>")
    assert "Spin a widget." in _section(body, HEADING_TEST_PLAN)
    plan = _section(body, HEADING_PLAN)
    assert "Phase 1: Spin" in plan and "Phase 2: Stop" in plan
    assert "not started" in plan


def test_no_origin_means_no_link_rather_than_a_wrong_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = lens_repo(tmp_path)
    (root / "docs" / "superpowers" / "plans").mkdir(parents=True)
    monkeypatch.chdir(root)
    _write(root)
    body = render_pr_body(root, _state())  # type: ignore[arg-type]
    assert HEADING_REQUIREMENTS in body and "/blob/" not in body


def test_a_run_with_no_spec_says_so_and_is_not_refused(repo: Path) -> None:
    body = render_pr_body(repo, _state(spec=None, plan=None))  # type: ignore[arg-type]
    assert "No spec" in _section(body, HEADING_REQUIREMENTS)
    assert missing_sections(body) == []


def test_a_spec_with_no_requirements_table_says_so(repo: Path) -> None:
    (repo / SPEC_REL).write_text("# Widgets\n\n## Verification\n\nstrategy: candidate\n")
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    assert "no Requirements table" in _section(body, HEADING_REQUIREMENTS)
    assert missing_sections(body) == []


# --- the size limit -----------------------------------------------------------------------


def test_over_the_limit_the_table_stays_whole_and_the_cuttable_sections_are_cut(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.record.pr_body as pr_body

    monkeypatch.setattr(pr_body, "BODY_SIZE_LIMIT", 600)
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    assert TABLE.rstrip("\n") in body
    cut = [line for line in body.splitlines() if line.startswith("cut for size: ")]
    assert cut and all(line.split(": ", 1)[1].startswith("https://") for line in cut)
    assert "Spin a widget." not in body
    # the Test Plan points at the spec, the Plan at the plan's own file
    assert _section(body, HEADING_TEST_PLAN).strip().endswith(SPEC_REL)
    assert _section(body, HEADING_PLAN).strip().endswith("_meta.yaml")
    for heading in ("## Findings", "## Cost", HEADING_REQUIREMENTS):
        assert heading in body


def test_a_cut_section_of_a_run_with_no_spec_prints_no_empty_link(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.record.pr_body as pr_body

    monkeypatch.setattr(pr_body, "BODY_SIZE_LIMIT", 100)
    body = render_pr_body(repo, _state(spec=None, plan=None))  # type: ignore[arg-type]
    assert "/blob/" not in body.replace(f"/blob/{_git(repo, 'rev-parse', 'HEAD')}/docs", "")
    assert "cut for size: the files under the feature root" in body


def test_an_oversize_body_keeps_every_line_deliver_reads(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p6-r2: the cut never touches the owed `Closes` lines, the historical reviews or the
    findings, whatever the size, and the forge still reads every closing ref."""
    import fr.record.pr_body as pr_body

    body = (
        "<!-- rendered by fr for run r1; edit above this line only -->\n\n"
        f"## Requirements\n\n{TABLE}\n\n## Test Plan\n\n{'x' * 70_000}\n\n"
        "## Findings\n\n- a finding\n\n"
        "## Historical reviews\n\n- review 1\n\n"
        "## Owed actions discharged\n\nCloses acme/widgets#12\nCloses acme/widgets#13\n\n"
        "## Cost\n\nnone\n"
    )
    out = pr_body._cut_for_size(body, repo, _state())  # type: ignore[arg-type]
    assert "x" * 100 not in out and "cut for size: " in out
    for keep in ("- a finding", "- review 1", "Closes acme/widgets#12", "Closes acme/widgets#13"):
        assert keep in out
    assert pr_body.closing_refs(out, as_github=True) == pr_body.closing_refs(body, as_github=True)
    assert [r for _l, _k, r in pr_body.closing_refs(out, as_github=True)] == [
        "acme/widgets#12",
        "acme/widgets#13",
    ]
    kept = ("## Requirements", "## Findings", "## Historical reviews", "## Owed actions discharged")
    assert pr_body.missing_sections(out, kept) == []


def test_pasted_spec_text_closes_nothing_but_fr_own_closes_lines_still_do(repo: Path) -> None:
    from fr.record.pr_body import closing_refs

    (repo / SPEC_REL).write_text(
        SPEC.replace("A widget spins.", "A widget spins, fixes #5 and Closes #959.")
        + "\n## Test Plan\n\n1. Check it, resolves example-org/widgets#7.\n"
    )
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    assert "fixes `#5`" in body and "Closes `#959`" in body
    assert closing_refs(body, as_github=True) == []
    full = body + "\n## Owed actions discharged\n\nCloses acme/widgets#12\n"
    assert [r for _l, _k, r in closing_refs(full, as_github=True)] == ["acme/widgets#12"]


def test_an_unpushed_commit_is_pinned_to_no_link(repo: Path) -> None:
    (repo / "extra.txt").write_text("x")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "more")
    # HEAD moved on: nothing remote holds it, so no link rather than one to a missing commit
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    assert "/blob/" not in body


def test_under_stealth_no_link_names_the_product_origin(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The artifacts sit in a tracking clone of another repository: a link built from the
    product's origin and the tracking clone's commit would be wrong."""
    import fr.artifacts.paths as paths

    other = repo.parent / "tracking"
    other.mkdir()
    _git(other, "init", "-q", "-b", "main")
    _git(other, "remote", "add", "origin", "https://github.com/example-org/tracking.git")
    monkeypatch.setattr(paths, "artifact_root", lambda _r: other)
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    assert "/blob/" not in body


def test_the_limit_is_the_forges() -> None:
    assert BODY_SIZE_LIMIT == 60_000


# --- under quiet: pinned to the fr commit, below features/<fid>/ --------------------------


def test_under_quiet_the_link_names_the_feature_root_at_the_fr_commit(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.paths import artifact_root

    root = quiet.root
    _git(root, "remote", "set-url", "origin", "https://github.com/example-org/widgets.git")
    feature = artifact_root(root)
    (feature / SPEC_REL).parent.mkdir(parents=True, exist_ok=True)
    (feature / SPEC_REL).write_text(SPEC)
    _git(quiet.wt, "add", "-A")
    _git(quiet.wt, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "commit", "-qm", "spec")  # fmt: skip
    sha = _git(quiet.wt, "rev-parse", "HEAD")
    _pushed(quiet.wt)

    body = render_pr_body(root, _state(plan=None))  # type: ignore[arg-type]

    rel = feature.relative_to(quiet.wt).as_posix()
    want = f"https://github.com/example-org/widgets/blob/{sha}/{rel}/{SPEC_REL}"
    assert want in _section(body, HEADING_REQUIREMENTS)
    assert rel.startswith("features/")


# --- p6-r6: the list form is verbatim, continuation lines included ---------------------------


def test_the_list_form_keeps_the_continuation_lines_the_parser_accepts() -> None:
    from fr.requirements import requirements_text

    spec = (
        "# S\n\n## Requirements\n\nR1. A widget spins\n"
        "and keeps spinning, on a continued line.\n\n"
        "R2. A widget stops.\n   - nested item\n\n## Test Plan\n\n1. go\n"
    )
    got = requirements_text(spec)
    assert got == (
        "R1. A widget spins\nand keeps spinning, on a continued line.\n\n"
        "R2. A widget stops.\n   - nested item"
    )
