"""What an installed fr says of a placement branch, for the fr-branch-* scenarios.

    python _fr_branch_says.py world <dir>       a made-up product whose `fr` is in the old layout
    python _fr_branch_says.py of <checkout>     the rows, the debt and the gates, as JSON
    python _fr_branch_says.py compare <a> <b>   every difference between two of those; exit 1

The interpreter decides which fr answers: the candidate's, or the released one's. Nothing is
compared as printed text, for the old fr and the new one word the same fact in their own way.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.unit.old_answers import answers, world  # noqa: E402


def said(root: Path) -> dict[str, Any]:
    """By old id: a converted branch is asked what each thing was called before."""
    every = answers(root)
    debt = every["debt"]
    return {
        "rows": every["matrix"],
        "revisions": every["revisions"],
        "contested rows": {r: True for r in every["contested"]},
        "retired rows": {found[1]: True for r in every["retired"]
                         if (found := re.search(r"\bid='([^']+)'", r)) is not None},
        "rows waiting for a label": {r: len(w) for r, w in every["awaiting"].items()},
        "owed work": {o["key"]: o["source"] for o in debt["owed"]},
        "rows in debt": {r["id"]: r["status"] for r in debt["acceptance"]["rows"]},
        "plans in debt": {p["name"]: kind for kind in ("archivable", "stale", "manual_open")
                          for p in debt["plans"][kind]},
        "gates of run": {_before(root, n.removesuffix(".yaml")): held
                         for n, held in every["gates"].items()},
        "files not read": {_unread(root, key): why for key, why in every["unread"].items()},
    }  # fmt: skip


def _unread(root: Path, key: str) -> str:
    """`<kind> <file>` by the run's old name, so both sides name the same file alike."""
    kind, _, name = key.partition(" ")
    if "/" in name or not name.endswith(".yaml"):
        return key
    return f"{kind} {_before(root, name.removesuffix('.yaml'))}"


def _before(root: Path, run: str) -> str:
    try:
        from fr.artifacts.layout import first_name, layout_for
    except ImportError:  # the released fr: its ids are the old ones
        return run
    return first_name(layout_for(root, read_only=True), "run", run)


def differences(old: dict[str, Any], new: dict[str, Any]) -> Iterator[str]:
    # A file stamped past the released fr (an in-flight feature that moved a kind, e.g.
    # omp-harness's run 13) is one the candidate reads: the candidate is newer, which is no
    # difference the conversion made. So is what that file says (a newer cursor's gates).
    too_new = {k for k, why in old.get("files not read", {}).items() if why == "newer"}
    too_new_runs = {k.partition(" ")[2] for k in too_new if k.startswith("run ")}
    for what in sorted({*old, *new}):
        was, now = old.get(what, {}), new.get(what, {})
        for key in sorted({*was, *now}):
            if what == "files not read" and key in too_new and key not in now:
                continue
            if what == "gates of run" and key in too_new_runs and key not in was:
                continue
            a, b = was.get(key), now.get(key)
            if what == "gates of run":
                a, b = _without_ops_gates(a), _without_ops_gates(b)
            if a != b:
                yield f"{what} {key}: {was.get(key)!r} -> {now.get(key)!r}"


_OPS_GATE = re.compile(r"(devops|ops-pre|ops-post)(@.+)?")


def _without_ops_gates(gates: Any) -> Any:
    """A run's gates less its ops gates. The two sides derive those by different rules on the
    same files: the released fr from `gate:devops`, the candidate from each op's phase
    (`ops-pre`/`ops-post`, spec 2026-12-09-gates-and-queue R29a), so a run with post-merge
    ops reads `{}` before and `ops-post` after with no file changed. The conversion is judged
    on what it can change: the files arrive with their bytes (checked on their own here), and
    every other gate must still match."""
    if not isinstance(gates, dict):
        return gates
    return {g: v for g, v in gates.items() if not _OPS_GATE.fullmatch(str(g))}


def main(verb: str, *args: str) -> int:
    if verb == "world":
        world(Path(args[0]))
        return 0
    if verb == "of":
        json.dump(said(Path(args[0]).resolve()), sys.stdout, sort_keys=True)
        return 0
    old, new = (json.loads(Path(a).read_text()) for a in args)
    found = list(differences(old, new))
    print("\n".join(found) or "the same: " + ", ".join(f"{len(v)} {k}" for k, v in old.items()))
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
