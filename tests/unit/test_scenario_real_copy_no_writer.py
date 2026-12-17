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
from pathlib import Path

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
