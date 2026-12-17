"""Gate instances and the environment grammar (spec 2026-11-29-tester-gate-walker R1-R3)."""

from __future__ import annotations

from fr import gates


def test_post_merge_gates_are_still_tester_and_devops() -> None:
    assert gates.POST_MERGE_GATES == {"tester", "ops-post"}


def test_parse_and_format_round_trip() -> None:
    from fr.gates import GateInstance

    tester = GateInstance.parse("tester")
    assert tester == GateInstance("tester", None)
    assert str(tester) == "tester"
    assert tester.gate == "tester"
    prod = GateInstance.parse("ops-post@prod")
    assert prod == GateInstance("ops-post", "prod")
    assert str(prod) == "ops-post@prod"
    assert prod.gate == "ops-post"


def test_parse_refuses_a_pre_merge_gate_an_unknown_gate_and_a_bad_env() -> None:
    import pytest
    from fr.gates import GateInstance

    for text in ("owner@x", "qa", "tester@Prod", "tester@" + "a" * 32, "tester@", "@prod"):
        with pytest.raises(ValueError, match="gate instance"):
            GateInstance.parse(text)


def test_instance_order() -> None:
    from fr.gates import instance_order

    assert [str(i) for i in instance_order(("staging", "prod"))] == [
        "ops-post",
        "tester",
        "ops-post@staging",
        "tester@staging",
        "ops-post@prod",
        "tester@prod",
    ]
    assert [str(i) for i in instance_order(())] == ["ops-post", "tester"]


def test_the_longest_env_fits_the_label_limit() -> None:
    from fr.gates import ENV_RE, env_fits

    env = "a" * 29  # spec 2026-12-09-gates-and-queue R29a: the longest written
    assert ENV_RE.fullmatch(env) and env_fits(env)
    assert not env_fits("a" * 30)
    assert len("gate:ops-post@" + env + "-passed") <= 50
    # read: the 31 fr wrote before (p1-r5), whose old `-passed` label still fits
    assert ENV_RE.fullmatch("a" * 31) and not ENV_RE.fullmatch("a" * 32)
    assert len("gate:dev" + "ops@" + "a" * 31 + "-passed") <= 50


def test_parse_envs_refuses_a_repeat_and_a_malformed_name() -> None:
    import pytest
    from fr.gates import parse_envs

    assert parse_envs("staging, prod") == ("staging", "prod")
    for bad in ("staging, staging", "Staging", "staging,, prod", ""):
        with pytest.raises(ValueError):
            parse_envs(bad)


def test_an_env_ending_in_passed_is_refused() -> None:
    """`gate:tester@x-passed` would read as tester@x's passed label (R1)."""
    import pytest
    from fr.gates import GateInstance, is_env, parse_envs

    assert not is_env("x-passed")
    assert is_env("passed") and is_env("x-passedx")
    with pytest.raises(ValueError, match="-passed"):
        parse_envs("staging, x-passed")
    with pytest.raises(ValueError, match="-passed"):
        GateInstance.parse("tester@x-passed")
