"""The bare copy fr-branch-convert-real-copy.sh clones has no writer but the scenario.

CI run 49976100485 failed `git clone "$ORIGIN" old/copy` with `fatal: hardlink different from
source at '.../objects/pack/tmp_pack_...'`: a local clone hardlinks the source's object files and
refuses one that changed while it ran. The scenario's `git fetch`es into the copy each start
`git maintenance run --auto --detach`, which repacks it in the background on a copy as big as
this repository, so the two clones raced a pack being written. Auto gc and auto maintenance are
off in the copy before anything is fetched into it (and before the conversion's push, whose
`receive.autogc` runs `gc --auto` there too)."""

from __future__ import annotations

import re
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scenarios" / "fr-branch-convert-real-copy.sh"


def _first(lines: list[str], pattern: str) -> int:
    found = [n for n, line in enumerate(lines) if re.search(pattern, line)]
    assert found, f"{SCRIPT.name} has no line matching {pattern!r}"
    return found[0]


def test_the_copy_runs_no_gc_and_no_maintenance_of_its_own_before_its_first_fetch() -> None:
    lines = SCRIPT.read_text().splitlines()
    made = _first(lines, r'git init -q --bare .*"\$ORIGIN"')
    fetched = _first(lines, r'git -C "\$ORIGIN" fetch')
    between = "\n".join(lines[made:fetched])
    assert re.search(r'git -C "\$ORIGIN" config gc\.auto 0', between), between
    assert re.search(r'git -C "\$ORIGIN" config maintenance\.auto false', between), between
