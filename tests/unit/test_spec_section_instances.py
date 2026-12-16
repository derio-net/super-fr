"""Environments and gate instances in a spec's `## Verification` section (spec
2026-11-29-tester-gate-walker R1, R2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.verification.rows import SpecVerification
from fr.verification.spec_section import SectionError, parse_section


def _spec(*lines: str) -> str:
    body = "\n".join(lines)
    return f"# T\n\n## Verification\n\n{body}\n\n## Test Plan\n\n1. x\n"


def test_environments_line_is_kept_in_order(tmp_path: Path) -> None:
    s = parse_section(_spec("strategy: candidate", "environments: staging, prod"))
    assert s is not None
    assert s.envs == ("staging", "prod")
    assert SpecVerification(tmp_path, s).envs == ("staging", "prod")
    assert SpecVerification(tmp_path, None).envs == ()


def test_an_environments_line_alone_is_the_section() -> None:
    s = parse_section(_spec("environments: staging"))
    assert s is not None
    assert s.envs == ("staging",)


def test_a_second_environments_line_is_refused_with_its_line_number() -> None:
    with pytest.raises(SectionError, match=r"line 6: a second `environments:` line"):
        parse_section(_spec("environments: staging", "environments: prod"))


def test_a_malformed_or_repeated_environment_is_refused_with_its_line() -> None:
    for bad in ("environments: Staging", "environments: staging, staging"):
        with pytest.raises(SectionError, match=r"line 5:"):
            parse_section(_spec(bad))


def test_gate_line_takes_an_instance() -> None:
    s = parse_section(
        _spec("gate: tester@staging", "gate: r1=ops-post@prod", "environments: staging, prod")
    )
    assert s is not None
    assert s.gate == "tester@staging"
    assert s.row_gates == {"r1": "ops-post@prod"}


def test_an_undeclared_env_is_refused() -> None:
    with pytest.raises(SectionError, match=r"line 6: .*'qa'.*not declared"):
        parse_section(_spec("environments: staging", "gate: tester@qa"))
    with pytest.raises(SectionError, match=r"line 5: .*not declared"):
        parse_section(_spec("gate: r1=ops-post@prod"))


def test_an_env_on_a_pre_merge_gate_is_refused() -> None:
    with pytest.raises(SectionError, match=r"line 6: .*owner@prod"):
        parse_section(_spec("environments: prod", "gate: owner@prod"))


def test_verification_set_writes_a_declared_instance_and_refuses_an_undeclared_one() -> None:
    """`fr verification set --gate tester@staging` (R2)."""
    import pytest
    from fr.verification.spec_section import SectionError, parse_section, rewrite_section

    text = "# S\n\n## Verification\n\nstrategy: candidate\nenvironments: staging\n"
    out = rewrite_section(text, gate="tester@staging")
    section = parse_section(out)
    assert section is not None and section.gate == "tester@staging"
    with pytest.raises(SectionError, match="prod"):
        rewrite_section(text, gate="tester@prod")
    with pytest.raises(SectionError):
        rewrite_section(text, gate="developer@staging")
