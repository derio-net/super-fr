"""The bare copy fr-branch-convert-real-copy.sh clones has no writer but the scenario.

CI run 49976100485 failed `git clone "$ORIGIN" old/copy` with `fatal: hardlink different from
source at '.../objects/pack/tmp_pack_...'`: a local clone hardlinks the source's object files and
refuses one that changed while it ran. The scenario's `git fetch`es into the copy each start
`git maintenance run --auto --detach`, which repacks it in the background on a copy as big as
this repository, so the two clones raced a pack being written. Auto gc and auto maintenance are
off in the copy before anything is fetched into it (and before the conversion's push, whose
`receive.autogc` runs `gc --auto` there too)."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

import pytest

SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"


def test_the_bare_copy_disables_automatic_pack_writers_before_fetch(tmp_path: Path) -> None:
    origin = tmp_path / "copy.git"
    subprocess.run(
        [
            "bash",
            "-ec",
            '. "$1/_common.sh"; . "$1/_fr_branch.sh"; init_copy "$2"',
            "bash",
            str(SCENARIOS),
            str(origin),
        ],
        cwd=tmp_path,
        check=True,
    )

    def config(key: str) -> str:
        return subprocess.check_output(
            ["git", "-C", str(origin), "config", "--local", "--get", key], text=True
        ).strip()

    assert config("gc.auto") == "0"
    assert config("maintenance.auto") == "false"


def _failing_beside(tmp_path: Path, after_wait: bool) -> tuple[float, Path, str]:
    """A script in the real-copy pattern: a background job that writes below $FRB_TOP after
    a long time, then a failure, before (or after) the `wait` that ends the job."""
    script = r"""
. "$1/_common.sh"; . "$1/_fr_branch.sh"
echo "$FRB_TOP"
slow() { sleep "$3"; mkdir -p "$FRB_TOP/late"; }
slow "$@" & job=$!
beside "$job"
if [ "$2" = after ]; then wait "$job"; alone; fi
fail "a failure while the job runs"
"""
    start = time.monotonic()
    done = subprocess.run(
        [
            "bash",
            "-c",
            script,
            "bash",
            str(SCENARIOS),
            *(["after", "1"] if after_wait else ["before", "20"]),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    top = Path(done.stdout.splitlines()[0])
    return time.monotonic() - start, top, done.stderr


@pytest.mark.parametrize("after_wait", [False, True])
def test_a_failure_beside_the_background_read_stops_it_and_removes_the_directory(
    tmp_path: Path, after_wait: bool
) -> None:
    """Review p2-r5: the EXIT trap removed $FRB_TOP while the released fr's read went on, so
    the script's caller waited for it and it wrote into the removed directory."""
    took, top, said = _failing_beside(tmp_path, after_wait)
    assert "SCENARIO FAIL: a failure while the job runs" in said
    assert took < 10, took
    assert not top.exists()
    time.sleep(1)
    assert not top.exists()
