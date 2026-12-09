"""vk.refs — lifecycle-independent ref normalization + resolution.

Truth table for the 2026-06-06 spec-path-repair design: refs in any
historical form (bare slug, active path, implemented path, legacy
archived-plans path, backticked/annotated table cell) normalize to the
bare slug and resolve against every lifecycle root, active first.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.refs import plan_slug, resolve_plan_ref, resolve_spec_ref

SLUG = "2026-06-04--obs--security-trace-analyst"


# ── plan_slug normalization ─────────────────────────────────────────


@pytest.mark.parametrize(
    "ref",
    [
        SLUG,
        f"{SLUG}/",
        f"{ARTIFACT_ROOT}/plans/{SLUG}",
        f"{ARTIFACT_ROOT}/plans/{SLUG}/",
        f"{ARTIFACT_ROOT}/implemented/plans/{SLUG}",
        f"{ARTIFACT_ROOT}/archived-plans/{SLUG}/",
        f"docs/{SLUG}",
        f"`{ARTIFACT_ROOT}/archived-plans/{SLUG}/`",
        f"`{ARTIFACT_ROOT}/archived-plans/{SLUG}/` (shipped via PR #146, archived 2026-05-17)",
    ],
)
def test_plan_slug_normalizes_every_historical_form(ref: str) -> None:
    assert plan_slug(ref) == SLUG


@pytest.mark.parametrize("placeholder", ["—", "-", ""])
def test_plan_slug_placeholder_passthrough_is_empty(placeholder: str) -> None:
    assert plan_slug(placeholder) == ""


# ── resolution fixtures ─────────────────────────────────────────────


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / f"{ARTIFACT_ROOT}/plans").mkdir(parents=True)
    (tmp_path / f"{ARTIFACT_ROOT}/implemented/plans").mkdir(parents=True)
    (tmp_path / f"{ARTIFACT_ROOT}/specs").mkdir(parents=True)
    (tmp_path / f"{ARTIFACT_ROOT}/implemented/specs").mkdir(parents=True)
    return tmp_path


# ── resolve_plan_ref ────────────────────────────────────────────────


@pytest.mark.parametrize(
    "ref",
    [
        SLUG,
        f"{ARTIFACT_ROOT}/plans/{SLUG}/",
        f"{ARTIFACT_ROOT}/archived-plans/{SLUG}/",
        f"`{ARTIFACT_ROOT}/archived-plans/{SLUG}/` (shipped via PR #146)",
    ],
)
@pytest.mark.parametrize("root", ["plans", "implemented/plans", "archived-plans"])
def test_resolve_plan_ref_any_form_any_root(repo: Path, ref: str, root: str) -> None:
    actual = repo / ARTIFACT_ROOT / root / SLUG
    actual.mkdir(parents=True, exist_ok=True)
    res = resolve_plan_ref(ref, repo)
    assert res.path == actual
    assert res.slug == SLUG


def test_resolve_plan_ref_absent_reports_all_tried(repo: Path) -> None:
    res = resolve_plan_ref(SLUG, repo)
    assert res.path is None
    tried = [str(p.relative_to(repo)) for p in res.tried]
    assert tried == [
        f"{ARTIFACT_ROOT}/plans/{SLUG}",
        f"{ARTIFACT_ROOT}/implemented/plans/{SLUG}",
        f"{ARTIFACT_ROOT}/archived-plans/{SLUG}",
    ]


def test_resolve_plan_ref_duplicate_roots_active_wins(repo: Path) -> None:
    active = repo / f"{ARTIFACT_ROOT}/plans" / SLUG
    archived = repo / f"{ARTIFACT_ROOT}/implemented/plans" / SLUG
    active.mkdir(parents=True)
    archived.mkdir(parents=True)
    res = resolve_plan_ref(SLUG, repo)
    assert res.path == active
    assert res.matches == (active, archived)  # ambiguity surfaced


@pytest.mark.parametrize("placeholder", ["—", "-", ""])
def test_resolve_plan_ref_placeholder_is_none(repo: Path, placeholder: str) -> None:
    res = resolve_plan_ref(placeholder, repo)
    assert res.path is None
    assert res.tried == ()


# ── resolve_spec_ref ────────────────────────────────────────────────

SPEC = "2026-06-06-spec-path-repair-design.md"


@pytest.mark.parametrize(
    "ref",
    [
        SPEC,
        SPEC.removesuffix(".md"),  # forgiving: bare name without extension
        f"{ARTIFACT_ROOT}/specs/{SPEC}",
        f"{ARTIFACT_ROOT}/archived-specs/{SPEC}",
        f"`{ARTIFACT_ROOT}/specs/{SPEC}`",
    ],
)
@pytest.mark.parametrize("root", ["specs", "implemented/specs", "archived-specs"])
def test_resolve_spec_ref_any_form_any_root(repo: Path, ref: str, root: str) -> None:
    actual = repo / ARTIFACT_ROOT / root / SPEC
    actual.parent.mkdir(parents=True, exist_ok=True)
    actual.write_text("# spec\n")
    res = resolve_spec_ref(ref, repo)
    assert res.path == actual


def test_resolve_spec_ref_absent_reports_all_tried(repo: Path) -> None:
    res = resolve_spec_ref(SPEC, repo)
    assert res.path is None
    tried = [str(p.relative_to(repo)) for p in res.tried]
    assert tried == [
        f"{ARTIFACT_ROOT}/specs/{SPEC}",
        f"{ARTIFACT_ROOT}/implemented/specs/{SPEC}",
        f"{ARTIFACT_ROOT}/archived-specs/{SPEC}",
    ]


def test_resolve_spec_ref_duplicate_roots_active_wins(repo: Path) -> None:
    active = repo / f"{ARTIFACT_ROOT}/specs" / SPEC
    archived = repo / f"{ARTIFACT_ROOT}/implemented/specs" / SPEC
    active.write_text("# a\n")
    archived.write_text("# b\n")
    res = resolve_spec_ref(SPEC, repo)
    assert res.path == active
    assert res.matches == (active, archived)


# ── pending-slice recognizer (#359, promoted from fr.migrate) ──


def test_is_pending_placeholder():
    """The first whitespace-delimited token is exactly `pending`/`tbd`
    (case-insensitive): a decided-but-unbuilt slice marker (#351/#359).
    A hyphen/slash continuation is a real slug, not a hold."""
    from fr.refs import is_pending_placeholder

    for cell in (
        "pending",
        "PENDING",
        "Pending",
        "tbd",
        "TBD",
        "pending — no plan yet",
        "pending (slice B)",
        # Raw backticked table cells (what `fr repair` passes) — outer
        # backticks stripped, then the first-token rule applies.
        "`pending`",
        "`tbd`",
        "`pending — no plan yet`",
        # First token is `pending` even with a LATER backtick span in the note
        # (must not let a trailing `path` steal precedence — review #359).
        "pending — see `docs/x`",
    ):
        assert is_pending_placeholder(cell), cell
    for cell in (
        "—",
        "-",
        "",
        "2026-05-10-x",
        f"{ARTIFACT_ROOT}/plans/2026-05-10-x/",
        f"`{ARTIFACT_ROOT}/plans/2026-05-10-x/`",
        "pendingish",
        "depending",
        "pending-cleanup",
        "`pending-cleanup`",
        "tbd-foo",
        "pending/x",
    ):
        assert not is_pending_placeholder(cell), cell
