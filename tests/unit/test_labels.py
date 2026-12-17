"""Tests for the canonical label registry."""

from __future__ import annotations

import re

import pytest
from fr import labels

HEX_RE = re.compile(r"^[0-9A-Fa-f]{6}$")


class TestLabelDef:
    def test_all_constants_have_six_char_hex_color(self) -> None:
        for ld in (
            labels.FR_READY,
            labels.MANUAL,
            labels.FR_IN_PROGRESS,
            labels.FR_PR_READY,
            labels.FR_SYNCED,
        ):
            assert HEX_RE.match(ld.color), f"{ld.name}: bad color {ld.color!r}"

    def test_all_constants_have_non_empty_description(self) -> None:
        for ld in (
            labels.FR_READY,
            labels.MANUAL,
            labels.FR_IN_PROGRESS,
            labels.FR_PR_READY,
            labels.FR_SYNCED,
        ):
            assert ld.description, f"{ld.name}: empty description"

    def test_lifecycle_names_are_unique(self) -> None:
        names = [
            labels.FR_READY.name,
            labels.MANUAL.name,
            labels.FR_IN_PROGRESS.name,
            labels.FR_PR_READY.name,
            labels.FR_SYNCED.name,
        ]
        assert len(names) == len(set(names))

    def test_lifecycle_names_match_spec(self) -> None:
        assert labels.FR_READY.name == "fr:ready"
        assert labels.MANUAL.name == "manual"
        assert labels.FR_IN_PROGRESS.name == "fr:in-progress"
        assert labels.FR_PR_READY.name == "fr:pr-ready"
        assert labels.FR_SYNCED.name == "fr:synced"

    @pytest.mark.parametrize("bad_color", ["", "abc", "abcde", "1234567", "xxxxxx", "#ABCDEF"])
    def test_rejects_non_hex_color(self, bad_color: str) -> None:
        with pytest.raises(ValueError, match="6-char hex"):
            labels.LabelDef("x", bad_color, "desc")

    def test_accepts_uppercase_and_lowercase_hex(self) -> None:
        labels.LabelDef("upper", "ABCDEF", "desc")
        labels.LabelDef("lower", "abcdef", "desc")
        labels.LabelDef("mixed", "AbCdEf", "desc")


class TestPlanLabel:
    def test_renders_name(self) -> None:
        assert labels.plan_label("foo").name == "plan:foo"

    def test_color_is_canonical(self) -> None:
        assert labels.plan_label("foo").color == labels.PLAN_LABEL_COLOR

    def test_description_includes_slug(self) -> None:
        assert "foo" in labels.plan_label("foo").description


class TestPhaseLabel:
    def test_renders_name(self) -> None:
        assert labels.phase_label(3).name == "phase:3"

    def test_color_is_canonical(self) -> None:
        assert labels.phase_label(3).color == labels.PHASE_LABEL_COLOR

    def test_description_includes_number(self) -> None:
        assert "3" in labels.phase_label(3).description


class TestNormalizeLabelSlug:
    """Frank's `YYYY-MM-DD--<layer>--<topic>` slugs produced labels with a
    leading dash (spec:) or an embedded date (plan:). Normalization strips
    the date prefix PLUS all dashes that follow it, in one place."""

    def test_strips_date_and_double_dash(self) -> None:
        assert (
            labels.normalize_label_slug("2026-05-27--auto--awx-deployment")
            == "auto--awx-deployment"
        )

    def test_strips_date_and_single_dash(self) -> None:
        assert labels.normalize_label_slug("2026-05-27-single-dash") == "single-dash"

    def test_no_date_prefix_passes_through(self) -> None:
        assert (
            labels.normalize_label_slug("agents--restart-resilience")
            == "agents--restart-resilience"
        )

    def test_date_not_at_start_passes_through(self) -> None:
        assert labels.normalize_label_slug("awx-2026-05-27-redo") == "awx-2026-05-27-redo"

    def test_date_only_slug_normalizes_to_empty(self) -> None:
        assert labels.normalize_label_slug("2026-05-27-") == ""

    def test_plan_label_strips_date_prefix(self) -> None:
        assert (
            labels.plan_label("2026-05-27--auto--awx-deployment").name
            == "plan:auto--awx-deployment"
        )

    def test_spec_label_has_no_leading_dash(self) -> None:
        assert (
            labels.spec_label("2026-05-27--auto--awx-deployment-design").name
            == "spec:auto--awx-deployment-design"
        )


class TestRegistryLookup:
    def test_lifecycle_dict_keys_are_role_names(self) -> None:
        assert set(labels.LIFECYCLE.keys()) == {
            "fr_ready",
            "fr_blocked",
            "manual",
            "in_progress",
            "pr_ready",
        }

    def test_lifecycle_values_match_module_constants(self) -> None:
        assert labels.LIFECYCLE["fr_ready"] is labels.FR_READY
        assert labels.LIFECYCLE["fr_blocked"] is labels.FR_BLOCKED
        assert labels.LIFECYCLE["manual"] is labels.MANUAL
        assert labels.LIFECYCLE["in_progress"] is labels.FR_IN_PROGRESS
        assert labels.LIFECYCLE["pr_ready"] is labels.FR_PR_READY


class TestBoundedLabelNames:
    """#249: GitHub caps label names at 50 chars. Slug-derived labels must
    stay within that, truncating with a stable hash so long slugs don't 422."""

    def test_long_plan_slug_label_bounded_to_50(self) -> None:
        slug = "2026-05-23--obs--hop-blog-edge-monitoring-rework-1"  # 50 -> 'plan:'+slug = 55
        lab = labels.plan_label(slug)
        assert len(lab.name) <= 50, f"label too long: {lab.name!r} ({len(lab.name)})"
        assert lab.name.startswith("plan:")
        # deterministic across calls
        assert labels.plan_label(slug).name == lab.name
        # distinct long slugs -> distinct labels (hash prevents collision)
        assert labels.plan_label(slug + "-extra").name != lab.name
        # full slug preserved in the human-readable description
        assert slug in lab.description

    def test_short_slug_labels_unchanged(self) -> None:
        assert labels.plan_label("2026-05-09-short").name == "plan:short"
        assert labels.spec_label("vk-rebuild-design").name == "spec:vk-rebuild-design"

    def test_long_spec_slug_label_bounded_to_50(self) -> None:
        lab = labels.spec_label("x" * 60)
        assert len(lab.name) <= 50 and lab.name.startswith("spec:")

    def test_labeldef_rejects_name_over_50_chars(self) -> None:
        with pytest.raises(ValueError, match="50"):
            labels.LabelDef("plan:" + "x" * 50, "B60205", "too long")

    def test_normalized_long_slug_skips_the_hash(self) -> None:
        # Raw 'plan:'+slug is 56 chars, but the NORMALIZED form fits under 50 —
        # normalization must run BEFORE bounding so no truncate+hash kicks in.
        slug = "2026-05-23--obs--hop-blog-edge-monitoring-rework-1"
        assert labels.plan_label(slug).name == "plan:obs--hop-blog-edge-monitoring-rework-1"

    def test_bounded_name_stays_within_50_for_any_prefix(self) -> None:
        # Even a pathological (over-long) prefix must not slice the value from
        # the end or overflow — the result is unconditionally clamped to 50.
        from fr.labels import _bounded_label_name

        out = _bounded_label_name("x" * 45 + ":", "some-long-value-here")
        assert len(out) <= 50
        out2 = _bounded_label_name("plan:", "y" * 200)
        assert len(out2) == 50 and out2.startswith("plan:")


def test_ready_fr_is_an_operator_label_distinct_from_approved_fr() -> None:
    assert labels.READY_FR.name == "ready-fr"
    assert labels.READY_FR.name != labels.APPROVED_FR.name


# --- gate instances (spec 2026-11-29-tester-gate-walker R4) -----------------------------


def test_gate_label_formats_an_instance() -> None:
    assert labels.gate_label("tester@staging").name == "gate:tester@staging"
    assert labels.gate_label("tester@staging", passed=True).name == "gate:tester@staging-passed"


def test_held_gates_returns_instances() -> None:
    held = {"gate:tester@staging", "gate:ops-post"}
    assert labels.held_gates(held) == {"tester@staging", "ops-post"}
    assert labels.held_gates(held | {"gate:tester@staging-passed"}) == {"ops-post"}


def test_passed_gates_returns_instances() -> None:
    names = {"gate:tester@staging", "gate:tester@staging-passed", "gate:ops-post-passed"}
    assert labels.passed_gates(names) == {"tester@staging", "ops-post"}


def test_pre_merge_held_is_held_by_ops_pre_alone() -> None:
    """Spec 2026-12-09-gates-and-queue R29a: `ops-post` holds no merge; `ops-pre` does."""
    assert labels.pre_merge_held({"gate:ops-post@prod"}) == set()
    assert labels.pre_merge_held({"gate:ops-post"}) == set()
    assert labels.pre_merge_held({"gate:ops-pre"}) == {"ops-pre"}
    assert labels.pre_merge_held({"gate:ops-pre", "gate:ops-pre-passed"}) == set()
    assert labels.pre_merge_held({"gate:tester@prod"}) == set()


def test_a_gate_label_naming_no_post_merge_gate_is_not_a_gate_label() -> None:
    names = {"gate:owner", "gate:", "gate:qa-passed", "gate:qa@prod"}
    assert labels.held_gates(names) == set()
    assert labels.passed_gates(names) == set()
    assert labels.pre_merge_held(names) == set()
    assert labels.malformed_gate_labels(names) == ()


def test_gh1833_a_malformed_label_of_a_post_merge_gate_holds_its_gate() -> None:
    """super-fr#1833: `gate:ops-post@Prod` (an env the grammar refuses) is not silently
    dropped: it keeps the PR held, and is named as malformed. It is no instance, so
    `held_gates` (what a caller passes or walks) does not hold it. A malformed `ops-pre`
    holds the merge (spec 2026-12-09-gates-and-queue R29a)."""
    assert labels.gate_held({"gate:ops-post@Prod"})
    assert labels.pre_merge_held({"gate:ops-post@Prod"}) == set()
    assert labels.pre_merge_held({"gate:ops-pre@prod"}) == {"ops-pre"}
    assert labels.pre_merge_held({"gate:Ops-Pre"}) == {"ops-pre"}
    assert labels.held_gates({"gate:ops-post@Prod"}) == set()
    assert labels.gate_held({"gate:tester@Bad"}) and labels.gate_held({"gate:tester@"})
    assert labels.malformed_holds({"gate:ops-post@Prod", "gate:tester"}) == {
        "gate:ops-post@Prod": "ops-post"
    }
    assert labels.malformed_gate_labels({"gate:ops-post@Prod", "gate:tester", "gate:owner"}) == (
        "gate:ops-post@Prod",
    )
    assert not labels.gate_held({"gate:tester", "gate:tester-passed", "gate:owner"})


def test_gh1833_a_malformed_hold_is_released_by_no_pass() -> None:
    """A malformed `-passed` label is never a pass, and a well-formed pass of the base gate
    does not release a malformed hold: only relabelling it does."""
    assert labels.passed_gates({"gate:ops-post@Prod-passed"}) == set()
    assert labels.gate_held({"gate:ops-post@Prod", "gate:ops-post@Prod-passed"})
    both = {"gate:ops-post@Prod", "gate:ops-post", "gate:ops-post-passed"}
    assert labels.pre_merge_held(both) == set()
    assert labels.gate_held(both) and labels.held_gates(both) == set()
    assert labels.malformed_holds({"gate:ops-post@Prod-passed"}) == {}
    assert labels.malformed_gate_labels({"gate:ops-post@Prod-passed"}) == (
        "gate:ops-post@Prod-passed",
    )


def test_gh1833_d_r3_a_case_variant_of_the_gate_name_is_malformed_not_ignored() -> None:
    """GitHub compares label names without case, so `gate:Devops` is a mistyped old hold:
    `ops-post`, and before the merge `ops-pre` too unless the plan says otherwise (R29b)."""
    assert labels.malformed_holds({"gate:Devops", "gate:DevOps@prod"}) == {
        "gate:DevOps@prod": "ops-post",
        "gate:Devops": "ops-post",
    }
    assert labels.pre_merge_held({"gate:Devops"}) == {"ops-pre"}
    assert labels.pre_merge_held({"gate:Devops"}, old_pre=False) == set()


def test_unscoped_labels_read_as_before() -> None:
    names = {"gate:tester", "gate:ops-post", "gate:ops-post-passed"}
    assert labels.held_gates(names) == {"tester"}
    assert labels.passed_gates(names) == {"ops-post"}
    assert labels.pre_merge_held(names) == set()
    assert labels.pre_merge_held({"gate:ops-pre"}) == {"ops-pre"}
