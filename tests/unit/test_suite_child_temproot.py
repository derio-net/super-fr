"""A pytest a test starts must not clean the host's shared temp root (gh#1940).

Every pytest process, at exit, deletes the old numbered `pytest-<n>` directories of
`$TMPDIR/pytest-of-<user>/` that no live session locks (`_pytest.pathlib.
cleanup_numbered_dir`). On a host where several sessions run the suite that root holds
gigabytes of fixture repositories, and the next pytest to exit pays for deleting them:
one inner pytest started by `test_suite_isolation_inherited_columns.py` spent about 30
minutes in that at-exit cleanup. So the suite points `PYTEST_DEBUG_TEMPROOT`, which pytest
reads for its temp root, at a directory inside this session's own base temp.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest


def test_a_child_pytest_gets_a_temp_root_inside_this_sessions(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    root = Path(os.environ["PYTEST_DEBUG_TEMPROOT"])
    assert root.is_dir()
    assert root.resolve().is_relative_to(tmp_path_factory.getbasetemp().resolve())
