"""The tip of a clean placement branch may say where to look, or add a suspicion. It never
takes a merged row, an owed state or a gate away (spec 2026-12-12-fr-branch-layout R20, R24, §E).

One property over every single later edit: each file that says something of a merged row is
deleted, made unreadable, and changed at each of its values; after each, every row that
had merged is there, as it was or owed, and every row in debt or held by a gate still is. A
read that is refused by name passes too: it removes nothing silently.

Every row a gate holds here has a walk recorded that would free it, so one that a change took
the gate from would read as walked: that it is still owed says that the gate still holds it."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from itertools import islice
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import clear_fold_cache, effective
from fr.acceptance.model import DEBT_STATUSES, AcceptanceError
from fr.placement import convert, unconverted
from fr.placement.merged import MergedPr

from tests.unit import old_branch as old
from tests.unit.old_branch import DAY, T0, git
from tests.unit.test_clean_gate_facts import (
    GATED,
    OLD_SPEC,
    PLAIN,
    WALK,
    Branch,
    _home,
    at,
    feature,
    run,
)
from tests.unit.test_placement_merged import FakeForge
from tests.unit.test_unconverted_read import publish

__all__ = ["_home"]

REF = "refs/remotes/origin/fr"
OWN, SQUASHED, APART, BY, JOINED, TORN, LOST, LIVE, AGAIN = (
    "2026-12-own", "2026-12-squashed", "2026-12-apart", "2026-12-by", "2026-12-joined",
    "2026-12-torn", "2026-12-lost", "2026-12-live", "2026-12-again",
)  # fmt: skip
LEGACY, FORMERLY = "repo/legacy-acceptance.yaml", "repo/formerly.yaml"


def rows(name: str, *changes: dict[str, Any], defines: bool = True, **status: str) -> str:
    """A fragment with a row of each id of *status*, citing the spec *name*."""
    each = [{"id": i.replace("_", "-"), "capability": "c", "acceptance": "a",
             "origin": [f"spec:{name}#R1"], "status": s} for i, s in status.items()]  # fmt: skip
    return yaml.safe_dump({"schema_version": 2, "feature": name, "repo": "o/p",
                           "rows": each if defines else [], "amendments": list(changes)},
                          sort_keys=False)  # fmt: skip


def move(row: str, status: str, base: int = 0, **more: Any) -> dict[str, Any]:
    return {"row": row, "op": "set-status", "base": base, "status": status, "notes": "n",
            "why": "w", **more}  # fmt: skip


def record(merge: str, head: str, pr: int | None = None) -> str:
    return f"- merged: {merge}\n  head: {head}\n" + (f"  pr: {pr}\n" if pr else "")


def made(branch: Branch) -> None:
    """Every way a row can stand, each in a feature of its own."""
    f = branch.facts
    squash = f["feat/c"][0], "c" * 40, f["feat/c"][2]  # its head never came to the default branch
    walked = move("gated", "walked", walk=WALK)
    branch.write(T0, {
        # merged with its run; a gate holds one row, and the walk claimed for it has no label
        at(OWN, "feature.yaml"): feature(f["feat/a"], "feat/a", formerly={"spec": OLD_SPEC}),
        at(OWN, "spec.md"): GATED.replace("spins", "gated"),
        at(OWN, "acceptance.yaml"): rows(OLD_SPEC, gated="walk-owed", plain="manual", fell="ci"),
        at(OWN, "runs/r/run.yaml"): run("feat/a"),
        # merged by a squash: only its record says so
        at(SQUASHED, "feature.yaml"): feature(squash, "feat/squashed"),
        at(SQUASHED, "acceptance.yaml"): rows(SQUASHED, squashed="manual"),
        at(SQUASHED, "after-merge/merged.yaml"): record(squash[2], squash[1], 9),
        # its spec was delivered by the run of another feature, whose default is a gate
        at(APART, "feature.yaml"): feature(f["feat/b"], "feat/b"),
        at(APART, "spec.md"): PLAIN,
        at(APART, "acceptance.yaml"): rows(APART, apart="walk-owed"),
        at(BY, "feature.yaml"): feature(f["feat/c"], "feat/c", spec=APART),
        at(BY, "runs/r/run.yaml"): run("feat/c", at(APART, "spec.md")),
        # joined: the rows stand at the merge of another directory
        at(JOINED, "feature.yaml"): feature(f["feat/a"], "feat/a-2", formerly={
            "features": ["feat__a-2", "moved__s"], "acceptance_merged": f["feat/c"][2],
            "merge_records": [{"base": f["feat/c"][0], "heads": [f["feat/c"][1]],
                               "merged": f["feat/c"][2]}]}),
        at(JOINED, "acceptance.yaml"): rows(JOINED, joined="manual"),
        # joined from a directory that merged with no record: where its rows stand is not known
        at(TORN, "feature.yaml"): feature(f["feat/a"], "feat/a-3", formerly={
            "features": ["feat__a-3", "moved__t"],
            "merge_records": [{"base": f["feat/c"][0], "heads": [f["feat/c"][1]]}]}),
        at(TORN, "acceptance.yaml"): rows(TORN, torn="manual"),
        # neither its run's merge nor the one named for its rows is here
        at(LOST, "feature.yaml"): feature((f["feat/a"][0], "b" * 40, ""), "feat/lost",
                                          formerly={"acceptance_merged": "a" * 40}),
        at(LOST, "acceptance.yaml"): rows(LOST, lost="manual"),
        # no head was recorded: the product's own branch, still there, says that it merged
        at(LIVE, "feature.yaml"): feature(None, "feat/live", base=f["feat/live"][0]),
        # its branch was used again, and merged a second time
        at(AGAIN, "feature.yaml"): feature(f["feat/again"], "feat/again"),
        at(AGAIN, "acceptance.yaml"): rows(AGAIN, again="manual"),
        LEGACY: rows("legacy", legacy="manual"),
        FORMERLY: f"acceptance_merged: {f['feat/a'][2]}\n",
    })  # fmt: skip
    for name, head in {"feat/c": "feat/c", "feat/live": "feat/live", "feat/again": "feat/last",
                       "feat/b": "feat/b"}.items():  # fmt: skip
        git(branch.repo, "update-ref", f"refs/remotes/origin/{name}", f[head][1])
    # an edit of a merged row: it counts only if the merge is put later than it was
    branch.write(T0 + 6 * DAY, {at(AGAIN, "acceptance.yaml"): rows(AGAIN, again="ci")})
    # after `feat/c` merged, and before its own merge
    branch.write(T0 + 9 * DAY, {at(LIVE, "acceptance.yaml"): rows(LIVE, live="manual")})
    branch.write(T0 + 20 * DAY, {
        at(OWN, "after-merge/merged.yaml"): record(f["feat/a"][2], f["feat/a"][1]),
        at(OWN, "after-merge/acceptance.yaml"): rows(OLD_SPEC, walked, move("fell", "failing")),
        at(APART, "after-merge/acceptance.yaml"): rows(APART, move("apart", "walked", walk=WALK)),
        at(TORN, "acceptance.yaml"): rows(TORN, torn="manual", late="manual"),
        LEGACY: rows("legacy", move("legacy", "failing"), legacy="manual"),
    })  # fmt: skip


def converted(branch: Branch) -> None:
    """A branch in the old layout, with what its conversion makes pushed."""
    repo = branch.repo
    built = convert.build(repo, git(repo, "rev-parse", REF), product=repo, default_branch="main")
    git(repo, "update-ref", REF, built.sha)


FILES = ("feature.yaml", "acceptance.yaml", "merged.yaml", "repo/")


@pytest.fixture(params=[made, converted], ids=["made", "converted"])
def branch(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Branch]:
    import fr.workflow.resolve as shapes

    real = shapes.resolve_workflow
    monkeypatch.setattr(
        shapes, "resolve_workflow",
        lambda *a, **k: real(*a, **k).model_copy(update={"verification": "live"}),
    )  # fmt: skip
    repo = tmp_path / "work"
    if request.param is converted:
        old.old_branch(repo)
        facts = {}
    else:
        facts = old.product(repo, {"feat/a": T0 + 3 * DAY, "feat/b": T0 + 5 * DAY,
                                   "feat/c": T0 + 8 * DAY, "feat/again": T0 + 4 * DAY,
                                   "feat/live": T0 + 10 * DAY, "feat/last": T0 + 12 * DAY,
                                   "feat/end": T0 + 13 * DAY})  # fmt: skip
        old.commits(repo, "refs/heads/fr", [(T0 - DAY, {"README.md": "read me\n"})])
    publish(repo)
    git(repo, "checkout", "-q", "--detach", "main")
    out = Branch(repo, facts)
    request.param(out)
    unconverted.clear()
    yield out
    unconverted.clear()


def state(branch: Branch) -> dict[str, tuple[bool, bool, Any]]:
    """Row -> (whether it is owed, whether it is contested, the row). The pull request of
    `feat/c` has passed both gates, and no other has."""
    passed = ("gate:tester-passed", "gate:devops-passed")
    prs = {
        name: [MergedPr(n, head, merge, labels=passed if name == "feat/c" else ())]
        for n, (name, (_, head, merge)) in enumerate(branch.facts.items())
    }
    clear_fold_cache()
    unconverted.clear()
    found = effective(branch.repo, forge=FakeForge(prs))  # type: ignore[arg-type]
    return {
        r.id: (r.status in DEBT_STATUSES or r.id in found.contested, r.id in found.contested, r)
        for r in found.matrix.rows
    }


# --- every single edit ------------------------------------------------------------------------


WORDS = {"capability", "acceptance", "origin", "levels", "notes", "why", "walk"}
"""What a fragment says in words: no change of one can take a row away, and a fragment without
one is as invalid as any other."""


def places(value: Any, path: tuple[Any, ...] = ()) -> Iterator[tuple[Any, ...]]:
    """Each place of a YAML value but the whole."""
    pairs = (
        value.items() if isinstance(value, dict)
        else enumerate(value) if isinstance(value, list) else ()
    )  # fmt: skip
    for key, below in pairs:
        if key in WORDS:
            continue
        yield (*path, key)
        yield from places(below, (*path, key))


def edited(data: Any, path: tuple[Any, ...], new: Any) -> str:
    """*data* with *new* at *path*, or without what is there (None)."""
    out = copy.deepcopy(data)
    within = out
    for key in path[:-1]:
        within = within[key]
    if new is None:
        del within[path[-1]]
    else:
        within[path[-1]] = new
    return yaml.safe_dump(out, sort_keys=False)


def edits(text: str, shas: list[str]) -> Iterator[tuple[str, str | None]]:
    """(what it is called, the text after it) for each edit of one file."""
    yield "deleted", None
    yield "no yaml", "x: [\n"
    yield "a comment first", f"# {shas[-1]}\n{text}"
    data = yaml.safe_load(text)
    if isinstance(data, dict) and "branch" in data:
        yield "fork = someone", edited({**data, "fork": ""}, ("fork",), "someone")
    for path in places(data):
        name = ".".join(map(str, path))
        value: Any = data
        for key in path:
            value = value[key]
        yield f"without {name}", edited(data, path, None)
        if not isinstance(value, str):
            continue
        new = (
            [s for s in shas if s != value] if len(value) == 40  # noqa: PLR2004
            else ["manual", "ci"] if path[-1] == "status"
            else [b for b in ("feat/c", "feat/b", "zzz") if b != value] if path == ("branch",)
            else ["retire"] if path[-1] == "op" else ["zzz"]
        )  # fmt: skip
        for n in new:
            yield f"{name} = {n[:12]}", edited(data, path, n)


def is_one_of(path: str, files: str) -> bool:
    """Whether *path* is one of the files of `FILES` that *files* names."""
    if files == "repo/":
        return path in (LEGACY, FORMERLY)
    return path.startswith("features/") and path.endswith(f"/{files}")


ALIKE = tuple(at(fid, "acceptance.yaml") for fid in (SQUASHED, APART, JOINED))
"""Fragments with one row and no amendment, whose rows are frozen like `OWN`'s: only what is
done to the whole file is tried on them."""


@pytest.mark.parametrize("third", range(3))
@pytest.mark.parametrize("which", FILES)
def test_no_single_later_edit_takes_anything_away(branch: Branch, which: str, third: int) -> None:
    """What is exempt is not tried, and is this: an amendment ADDED to a ledger, which is how a
    row leaves debt; a feature's whole directory deleted, the recorded limit, which is no edit
    of one file; and two files changed together."""
    repo = branch.repo
    before, tip = state(branch), git(repo, "rev-parse", REF)
    line = git(repo, "rev-list", "--first-parent", "main").split()
    shas = [line[-2], "e" * 40]
    names = git(repo, "ls-tree", "-r", "--name-only", tip).splitlines()
    files = [p for p in names if is_one_of(p, which)]
    full = at(SQUASHED, "feature.yaml") in names
    assert len(before) > 1 and files
    if full:
        assert {rid for rid, (_, contested, _) in before.items() if contested} == {
            "torn", "late", "lost"}  # fmt: skip
    bad: list[str] = []
    refused: list[str] = []
    tried = 0
    every = (
        (path, what, text)
        for path in files
        for what, text in edits(git(repo, "show", f"{tip}:{path}") + "\n", shas)
        if path not in ALIKE or not (" = " in what or "without" in what)
        if full or " = " not in what  # a converted branch is tried with what is taken away alone
    )
    for path, what, text in islice(every, third, None, 3):
        tried += 1
        git(repo, "update-ref", REF, tip)
        branch.write(T0 + 60 * DAY, {path: text})
        try:
            after = state(branch)
        except AcceptanceError as e:
            refused.append(f"{path} {what}")
            if not any(n in str(e) for n in (path, path.rsplit("/", 1)[0])):
                bad.append(f"{path} {what}: refused, and not by name: {e}")
            continue
        for rid, (owed, _, row) in before.items():
            now = after.get(rid)
            if now is None:
                bad.append(f"{path} {what}: {rid} is gone")
            elif owed and not now[0]:
                bad.append(f"{path} {what}: {rid} is owed no more")
            elif now[2] != row and not now[1]:
                bad.append(f"{path} {what}: {rid} is another, and not contested")
    assert tried > 2 and len(refused) <= tried / 4, refused
    assert not bad, f"{len(bad)} of {tried}:\n" + "\n".join(bad)
