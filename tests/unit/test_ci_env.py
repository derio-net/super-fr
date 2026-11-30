"""`fr.ci_env`: the one "is this CI?" answer, in a leaf module (spec R9)."""

from __future__ import annotations

import ast
from pathlib import Path

import fr.artifacts.trigger as trigger
import fr.ci_env as ci_env


def test_in_ci_reads_a_truthy_marker() -> None:
    assert ci_env.in_ci({"CI": "true"}) is True
    assert ci_env.in_ci({"CI": "false"}) is False
    assert ci_env.in_ci({}) is False


def test_trigger_re_exports_the_same_objects() -> None:
    assert ci_env.CI_ENV_VARS is trigger.CI_ENV_VARS
    assert trigger.in_ci is ci_env.in_ci


def test_fr_ci_env_imports_no_other_fr_module() -> None:
    tree = ast.parse(Path(ci_env.__file__).read_text())
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        assert not [n for n in names if n == "fr" or n.startswith("fr.")], names
