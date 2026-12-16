"""The real shells the hc tests run a sent or typed line through.

CI's runners have bash and no zsh, so a line is run by zsh only where zsh is installed: a
fake terminal that reports zsh runs its line through bash when zsh is absent (the shell under
test is still a real one), and a test parametrized over both shells skips its zsh case there.
"""

from __future__ import annotations

import shutil

import pytest

HAS_ZSH = shutil.which("zsh") is not None
DEFAULT_SHELL = "zsh" if HAS_ZSH else "bash"
"""The shell a fake terminal is: zsh where it is installed, else bash."""

SHELLS = [
    pytest.param("bash", id="bash"),
    pytest.param(
        "zsh", id="zsh", marks=pytest.mark.skipif(not HAS_ZSH, reason="zsh is not installed")
    ),
]
"""`bash` and `zsh` for `pytest.mark.parametrize`; the zsh case skips where zsh is absent."""


def real_shell(name: str) -> str:
    """The program that runs a line for a terminal whose shell is *name*: zsh falls back to
    bash where zsh is not installed; any other name is itself."""
    return "bash" if name == "zsh" and not HAS_ZSH else name


def shell_argv(name: str, line: str) -> list[str]:
    """`<shell> [-f] -c <line>` for a terminal whose shell is *name* (`-f`: no zsh rc file)."""
    shell = real_shell(name)
    return [shell, *(["-f"] if shell == "zsh" else []), "-c", line]
