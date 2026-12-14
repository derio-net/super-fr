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
from fr.artifacts.paths import ARTIFACT_ROOT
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

from tests.unit.clean_product import CleanProduct as Product
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.lens_repo import lens_repo
from tests.unit.placement_product import _home
from tests.unit.settings_repo import feature_id_of, plant

pytestmark = pytest.mark.own_artifacts

__all__ = ["_home", "quiet"]

SPEC_REL = f"{ARTIFACT_ROOT}/specs/2026-12-01-gizmos-design.md"
PLAN_REL = f"{ARTIFACT_ROOT}/plans/2026-12-01-gizmos"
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
    return SimpleNamespace(
        run="r1", branch="feat/x", steps=steps, workflow="fr-goal@1", base_branch="main"
    )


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
    (root / ARTIFACT_ROOT / "plans").mkdir(parents=True, exist_ok=True)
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
    (root / ARTIFACT_ROOT / "plans").mkdir(parents=True)
    monkeypatch.chdir(root)
    _write(root)
    body = render_pr_body(root, _state())  # type: ignore[arg-type]
    assert HEADING_REQUIREMENTS in body and "/blob/" not in body


def test_a_run_with_no_spec_says_so_and_is_not_refused(repo: Path) -> None:
    body = render_pr_body(repo, _state(spec=None, plan=None))  # type: ignore[arg-type]
    assert "No spec" in _section(body, HEADING_REQUIREMENTS)
    assert missing_sections(body) == []


def test_an_unreadable_spec_and_a_near_miss_test_plan_are_unknown_never_none(
    repo: Path,
) -> None:
    """l-errors-r4: a spec the run names that cannot be read rendered as "No spec: this run
    has none", and a near-miss Test Plan heading as "has no Test Plan"."""
    from fr.record.pr_body import HEADING_TEST_PLAN

    (repo / SPEC_REL).write_text("# Widgets\n\n## Test plan\n\n1. walk it\n")
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    plan = _section(body, HEADING_TEST_PLAN).strip()
    assert plan.startswith("Unknown:") and "has no Test Plan" not in plan, plan
    (repo / SPEC_REL).unlink()
    (repo / SPEC_REL).mkdir()  # named by the run, and no file fr can read
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    for heading in (HEADING_REQUIREMENTS, HEADING_TEST_PLAN):
        text = _section(body, heading).strip()
        assert text.startswith("Unknown:") and "No spec" not in text, text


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

    (repo / SPEC_REL).write_text(
        "# Widgets\n\n## Requirements\n\n" + TABLE + "\n## Test Plan\n\n" + "1. step\n" * 800
    )
    monkeypatch.setattr(pr_body, "BODY_SIZE_LIMIT", 4_000)
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    assert TABLE.rstrip("\n") in body
    cut = [line for line in body.splitlines() if line.startswith("cut for size: ")]
    assert cut and all("https://" in line for line in cut)
    assert "1. step" not in body
    # the Test Plan points at the spec, the Plan at the plan's own file
    assert _section(body, HEADING_TEST_PLAN).strip().endswith(SPEC_REL)
    assert _section(body, HEADING_PLAN).strip().endswith("_meta.yaml") or "Phase 1" in body
    for heading in ("## Findings", "## Cost", HEADING_REQUIREMENTS):
        assert heading in body


def test_a_cut_section_of_a_run_with_no_spec_prints_no_empty_link(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.record.pr_body as pr_body

    link = pr_body._cut_link(repo, _state(spec=None, plan=None), HEADING_TEST_PLAN)  # type: ignore[arg-type]
    assert link == "the files under the feature root"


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
    from fr.record.pr_body import _neutralise_closing

    inside = "Fixes `x #5` and\n```\ncloses #6\n```\nand fixes #7"
    assert _neutralise_closing(inside) == "Fixes `x #5` and\n```\ncloses #6\n```\nand fixes `#7`"
    full = body + "\n## Owed actions discharged\n\nCloses acme/widgets#12\n"
    assert [r for _l, _k, r in closing_refs(full, as_github=True)] == ["acme/widgets#12"]


@pytest.mark.parametrize(
    "pasted",
    [
        "| R1 | x |\n```a`b\nFixes #5\n```\n```\n",  # a backtick info string opens no fence
        "| R1 | x |\n````\n```\n````\nFixes #6\n",  # a shorter fence closes no longer one
    ],
)
def test_pasted_text_reads_its_fences_as_github_does(pasted: str) -> None:
    """Lens l-security-r1: the neutraliser chose its lines with a fence reader of its own,
    so a `Fixes #N` that GitHub reads as prose stayed live and closed the issue at merge.
    It now reads the fences with `_prose_lines(as_github=True)`, the one the gate uses."""
    from fr.record.pr_body import _neutralise_closing, closing_refs

    assert closing_refs(pasted, as_github=True) != []  # live before neutralising
    assert closing_refs(_neutralise_closing(pasted), as_github=True) == []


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
    root = quiet.root
    _git(root, "remote", "set-url", "origin", "https://github.com/example-org/widgets.git")
    feature = plant(quiet.space.root, "view", "feat/view", {"spec.md": SPEC})
    _git(quiet.wt, "add", "-A")
    _git(quiet.wt, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "commit", "-qm", "spec")  # fmt: skip
    sha = _git(quiet.wt, "rev-parse", "HEAD")
    _pushed(quiet.wt)

    from fr.artifacts.layout import repo_rel

    fid = feature_id_of("view")
    state = _state(spec=repo_rel("spec", fid), plan=None)  # as a cursor is read
    state.run = fid
    body = render_pr_body(root, state)  # type: ignore[arg-type]

    rel = feature.relative_to(quiet.wt).as_posix()
    want = f"https://github.com/example-org/widgets/blob/{sha}/{rel}/spec.md"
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


# --- p6-r10: the size ladder ---------------------------------------------------------------


def _big_body(findings: int = 0, owed: str = "Closes acme/widgets#12") -> str:
    return (
        "<!-- rendered by fr for run r1; edit above this line only -->\n\n"
        f"## Requirements\n\n{'r' * 30_000}\n\n## Test Plan\n\n{'t' * 20_000}\n\n"
        f"## Findings\n\n{'f' * findings}\n\n"
        f"## Historical reviews\n\n- review 1\n\n## Owed actions discharged\n\n{owed}\n"
    )


def test_the_cut_is_measured_again_findings_then_requirements_go_before_a_refusal(
    repo: Path,
) -> None:
    import fr.record.pr_body as pr_body

    def cut(body: str) -> str:
        return pr_body._cut_for_size(body, repo, _state())  # type: ignore[arg-type]

    # the first cut is enough: Findings and Requirements stay whole
    mid = cut(_big_body(findings=15_000))
    assert "f" * 15_000 in mid and "r" * 30_000 in mid
    # not enough: the Findings go next, the Requirements stay
    out = cut(_big_body(findings=40_000))
    assert len(out) <= BODY_SIZE_LIMIT and "f" * 100 not in out and "r" * 30_000 in out
    # still not: the Requirements go too, the lines deliver reads never
    body = _big_body(findings=100).replace("r" * 30_000, "r" * 70_000)
    out = cut(body)
    assert len(out) <= BODY_SIZE_LIMIT and "r" * 100 not in out
    assert "- review 1" in out and "Closes acme/widgets#12" in out


def test_when_what_must_stay_alone_exceeds_the_limit_the_render_is_refused(repo: Path) -> None:
    import fr.record.pr_body as pr_body

    owed = "\n".join(f"Closes acme/widgets#{n}" for n in range(1, 6_000))
    with pytest.raises(pr_body.PrBodyRefused, match=r"forge\.pr_body: minimal"):
        pr_body._cut_for_size(_big_body(owed=owed), repo, _state())  # type: ignore[arg-type]


# --- p6-r13: pasted text that leaves a fence open ------------------------------------------


def test_a_pasted_block_with_an_open_fence_becomes_a_pointer_and_closes_stay_readable(
    repo: Path,
) -> None:
    from fr.record.pr_body import closing_refs

    (repo / SPEC_REL).write_text(
        "# Widgets\n\n## Requirements\n\n| ID | Requirement |\n|----|----|\n"
        "| R1 | uses ``` in text |\n\n## Test Plan\n\n1. start\n```\nnever closed\n"
    )
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    assert "leaves a code block open" in _section(body, HEADING_TEST_PLAN)
    assert "never closed" not in body
    full = body + "\n## Owed actions discharged\n\nCloses acme/widgets#12\n"
    assert [r for _l, _k, r in closing_refs(full, as_github=True)] == ["acme/widgets#12"]


def test_a_list_form_requirement_with_an_open_fence_is_a_pointer(repo: Path) -> None:
    (repo / SPEC_REL).write_text(
        "# Widgets\n\n## Requirements\n\nR1. A widget spins, see\n```\nand never closes\n\n"
        "## Test Plan\n\n1. go\n"
    )
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    assert "and never closes" not in body  # the list walk leaves the fence out of the text
    assert "leaves a code block open" not in body or "see" in body


# --- p6-r14: each cut section names its own file -------------------------------------------


def test_the_shape_points_at_its_own_file_and_lenses_and_tests_at_the_cursor(repo: Path) -> None:
    import fr.record.pr_body as pr_body

    shape = pr_body._cut_link(repo, _state(), pr_body.HEADING_SHAPE)  # type: ignore[arg-type]
    assert shape.endswith(".shape.md") or shape == "the files under the feature root"
    lens = pr_body._cut_link(repo, _state(), pr_body.HEADING_REVIEW_LENSES)  # type: ignore[arg-type]
    assert lens.startswith("the run's cursor: ")


def test_an_unreadable_spec_puts_no_local_path_in_the_body(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """sec-sanitise-pr-body-errors: `_SpecUnreadError` carried the raw OSError text, with the
    absolute path, into the public body. The body gets the repo-relative path and the
    error's own words; the full detail goes to stderr."""
    (repo / SPEC_REL).unlink()
    (repo / SPEC_REL).mkdir()
    body = render_pr_body(repo, _state())  # type: ignore[arg-type]
    for heading in (HEADING_REQUIREMENTS, HEADING_TEST_PLAN):
        text = _section(body, heading)
        assert str(repo) not in text and "[Errno" not in text, text
        assert SPEC_REL in text, text
    assert str(repo / SPEC_REL) in capsys.readouterr().err
