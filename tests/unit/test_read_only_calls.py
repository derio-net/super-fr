"""Which tool calls prove that a subagent only read (spec 2026-12-batch-review-convergence R12):
an allowlist, so whatever fr does not know counts as a call that may have written a file."""

from __future__ import annotations

import pytest
from fr.run.read_only_calls import may_write

pytestmark = pytest.mark.own_artifacts


@pytest.mark.parametrize("tool", ["read", "grep", "glob", "Read", "Grep", "SubagentHandback"])
def test_a_reading_tool_is_no_write(tool: str) -> None:
    assert may_write(tool, {"path": "src/a.py"}) is None


@pytest.mark.parametrize(
    "tool", ["edit", "write", "ast_edit", "Edit", "Write", "NotebookEdit", "task", "eval", "new"]
)
def test_any_other_tool_may_write(tool: str) -> None:
    assert f"`{tool}`" in (may_write(tool, {}) or "")


@pytest.mark.parametrize(
    "command",
    [
        "git diff abc..def -- src | head -50",
        "cd /repo && git --no-pager log --oneline -5 2>&1 | tail -3",
        "rg -n 'a|b > c' src 2>/dev/null; echo done",
        "sed -n '10,$p' src/a.py",
        "git -C /repo show HEAD:src/a.py",
        "find src -name '*.py' -type f | sort -u | wc -l",
        "[ -f a ] && cat a  # a > b",
        'grep -n "it\'s" a.md',
    ],
)
def test_a_shell_command_that_only_reads(command: str) -> None:
    assert may_write("bash", {"command": command, "i": "Reading"}) is None


@pytest.mark.parametrize(
    "command",
    [
        "uv run pytest -q",
        "python3 -c 'print(1)'",
        "cat a > src/fix.py",
        "echo x >> src/fix.py",
        "cat a >/dev/nullify",
        "echo x | tee src/fix.py",
        "sed -i 's/a/b/' src/fix.py",
        "sed -n '1w src/fix.py' a",
        "sort -o src/fix.py a",
        "uniq a src/fix.py",
        "find . -delete",
        "find . -exec touch {} +",
        "git checkout HEAD~1 -- src",
        "git -c core.pager=x log",
        "git diff --output=src/fix.py",
        "git diff --outp=src/fix.py",
        "git grep -Otouch x",
        "git diff {--output=src/fix.py,HEAD}",
        "git diff *",
        'git diff ""*',
        "rg --pre=touch x",
        'echo "$(touch x)"',
        "echo `touch x`",
        "cat <<E\nx\nE",
        "cat a & touch b",
        "PATH=/x git diff",
        "alias cat=touch",
        "cat 'a",
        "for f in a; do rm a; done",
    ],
)
def test_a_shell_command_that_may_write(command: str) -> None:
    assert may_write("Bash", {"command": command}) is not None


def test_a_shell_call_with_an_environment_or_no_command_may_write() -> None:
    assert may_write("bash", {"command": "git diff", "env": {"GIT_EXTERNAL_DIFF": "x"}})
    assert may_write("bash", {})
