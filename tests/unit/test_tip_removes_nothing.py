"""The tip of a clean placement branch may say where to look, or add a suspicion. It never
takes a merged row, an owed state or a gate away (spec 2026-12-12-fr-branch-layout R20, R24, §E).

One property over every single later edit: each file that says something of a merged row is
deleted, made unreadable, and changed at each of its values; after each, every row that
had merged is there, as it was or owed, and every row in debt or held by a gate still is. A
read that is refused by name passes too: it removes nothing silently.

It is asked of three branches: one written in the clean layout, one a conversion made, and one
in the old layout, which is converted after the edit.

A read takes as long for many features as for few (its time is that of starting git), so each
branch holds `COPIES` copies of its features, every read is of another edit to every one of
them, and no feature has two edits at once.

Every row a gate holds here has a walk recorded that would free it, so one that a change took
the gate from would read as walked: that it is still owed says that the gate still holds it."""

from __future__ import annotations

import copy
import re
from collections.abc import Iterator, Mapping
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
COPIES = "abcdef"

NAMES = re.compile(
    r"2026-12[-/](?:own|squashed|apart|by|joined|torn|lost|live|again)\b"
    r"|feat(?:/|__)[a-z]+(?:-\d)?\b|moved(?:/|__)(?!legacy)(?:\d{4}-\d\d-\d\d-)?[a-z]+\b"
    r"|2026-12-\d\d-(?:feat-)?[a-z]+\b"
    r"|\b(?:gated|plain|fell|squashed|apart|joined|torn|late|lost|alive|again|r1|r2)\b"
)
"""What tells one feature, branch, run, spec, plan or row from another."""


def copied(files: Mapping[str, str | None]) -> dict[str, str | None]:
    """*files*, and what belongs to one feature once for each of `COPIES`."""
    out: dict[str, str | None] = {}
    for path, text in files.items():
        if NAMES.search(path) is None:
            out[path] = text
            continue
        for k in COPIES:
            each = re.compile(NAMES).sub
            out[each(rf"\g<0>{k}", path)] = None if text is None else each(rf"\g<0>{k}", text)
    return out


def scenario(path: str) -> tuple[str, str]:
    """(whose file it is, which copy of it): two that share a merged row are one."""
    parts = path.split("/")
    if parts[0] == "repo" or "legacy" in path:
        return "legacy", COPIES[0]
    if re.fullmatch(r"\d{4}-\d\d", parts[1]) is None:
        return "old", parts[1][-1]  # `feat__x` has the run of what `moved__<spec>` holds
    return "apart" if parts[2][:-1] == "by" else parts[2][:-1], parts[2][-1]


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
    branch.write(T0, copied({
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
    }))  # fmt: skip
    for name, head in {"feat/c": "feat/c", "feat/live": "feat/live", "feat/again": "feat/last",
                       "feat/b": "feat/b"}.items():  # fmt: skip
        for k in COPIES:
            git(branch.repo, "update-ref", f"refs/remotes/origin/{name}{k}", f[head][1])
    # an edit of a merged row: it counts only if the merge is put later than it was
    branch.write(T0 + 6 * DAY,
                 copied({at(AGAIN, "acceptance.yaml"): rows(AGAIN, again="ci")}))  # fmt: skip
    # after `feat/c` merged, and before its own merge
    branch.write(T0 + 9 * DAY,
                 copied({at(LIVE, "acceptance.yaml"): rows(LIVE, alive="manual")}))  # fmt: skip
    branch.write(T0 + 20 * DAY, copied({
        at(OWN, "after-merge/merged.yaml"): record(f["feat/a"][2], f["feat/a"][1]),
        at(OWN, "after-merge/acceptance.yaml"): rows(OLD_SPEC, walked, move("fell", "failing")),
        at(APART, "after-merge/acceptance.yaml"): rows(APART, move("apart", "walked", walk=WALK)),
        at(TORN, "acceptance.yaml"): rows(TORN, torn="manual", late="manual"),
        LEGACY: rows("legacy", move("legacy", "failing"), legacy="manual"),
    }))  # fmt: skip


def unconverted_(branch: Branch) -> None:
    """A branch in the old layout: its readers convert it."""


def converted(branch: Branch) -> None:
    """What the conversion of one makes, pushed."""
    repo = branch.repo
    built = convert.build(repo, git(repo, "rev-parse", REF), product=repo, default_branch="main")
    git(repo, "update-ref", REF, built.sha)


@pytest.fixture(params=[made, converted, unconverted_], ids=["made", "converted", "old"])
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
    if request.param is not made:
        old.old_branch(repo, copies=copied)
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
        f"{name}{k}": [MergedPr(n, head, merge, labels=passed if name == "feat/c" else ())]
        for n, (name, (_, head, merge)) in enumerate(branch.facts.items())
        for k in COPIES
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


def edits(path: str, text: str, shas: list[str]) -> Iterator[tuple[str, str | None]]:
    """(what it is called, the text after it) for each edit of one file."""
    yield "deleted", None
    if not path.endswith(".yaml"):
        yield "empty", ""
        for n in (*shas, "feat/zzz"):
            yield n[:12], f"{n}\n"
        return
    yield "no yaml", "x: [\n"
    yield "a comment first", f"# {shas[-1]}\n{text}"
    data = yaml.safe_load(text)
    if isinstance(data, dict) and "branch" in data:
        yield "fork = someone", edited({**data, "fork": ""}, ("fork",), "someone")
    for at_ in places(data):
        name = ".".join(map(str, at_))
        value: Any = data
        for key in at_:
            value = value[key]
        yield f"without {name}", edited(data, at_, None)
        if not isinstance(value, str):
            continue
        new = (
            [s for s in shas if s != value] if len(value) == 40  # noqa: PLR2004
            else ["manual", "ci"] if at_[-1] == "status"
            else [f"feat/{b}{value[-1]}" for b in "cbz" if b != value[-2]] if at_ == ("branch",)
            else ["retire"] if at_[-1] == "op" else ["zzz"]
        )  # fmt: skip
        for n in new:
            yield f"{name} = {n[:12]}", edited(data, at_, n)


SAYING = re.compile(
    r"(features/|ledger/|repo/).*(feature|acceptance|merged|formerly|features/[^/]+|runs/[^/]+)"
    r"\.yaml|features/[^/]+/(OWNER|BASE|HEADS|merged\.yaml)|.*specs?(/[^/]+)?\.md"
)
"""The files that say something of a row, or of the merge and the gate it is judged by."""
Edit = tuple[str, str, str | None]
"""(the file, what is done to it, its text then)."""


def reads(repo: Path, tip: str, shas: list[str]) -> list[list[Edit]]:
    """Every edit of every file, in as few reads as hold one of each copy's features. There is
    one file of legacy rows, so each edit of what is said of them has a read of its own; the
    branch written here has them all, and on another one each thing is only taken away."""
    each: dict[tuple[str, str], list[Edit]] = {}
    names = git(repo, "ls-tree", "-r", "--name-only", tip).splitlines()
    for path in names:
        if SAYING.fullmatch(path) is not None:
            text = git(repo, "show", f"{tip}:{path}") + "\n"
            some = scenario(path)[0] == "legacy" and at(f"{OWN}a", "feature.yaml") not in names
            each.setdefault(scenario(path), []).extend(
                (path, what, after) for what, after in edits(path, text, shas)
                if not some or what in ("deleted", "no yaml") or what.startswith("without ")
            )  # fmt: skip
    out: list[list[Edit]] = []
    for (whose, copy_), found in each.items():
        of = 1 if whose == "legacy" else len(COPIES)
        for n, edit in enumerate(found[COPIES.index(copy_) :: of]):
            out += [[] for _ in range(n + 1 - len(out))]
            out[n].append(edit)
    return out


PARTS = 3


@pytest.mark.parametrize("part", range(PARTS))
def test_no_single_later_edit_takes_anything_away(branch: Branch, part: int) -> None:
    """What is exempt is not tried, and is this: an amendment ADDED to a ledger, which is how a
    row leaves debt; a feature's whole directory deleted, the recorded limit, which is no edit
    of one file; and two files of a feature changed together."""
    repo = branch.repo
    before, tip = state(branch), git(repo, "rev-parse", REF)
    line = git(repo, "rev-list", "--first-parent", "main").split()
    assert len(before) > len(COPIES)
    if branch.facts:
        assert {rid for rid, (_, contested, _) in before.items() if contested} == {
            f"{name}{k}" for name in ("torn", "late", "lost") for k in COPIES}  # fmt: skip
    bad: list[str] = []
    refused = tried = 0
    for batch in reads(repo, tip, [line[-2], "e" * 40])[part::PARTS]:
        tried += len(batch)
        while batch:
            git(repo, "update-ref", REF, tip)
            branch.write(T0 + 60 * DAY, {path: text for path, _, text in batch})
            try:
                after = state(branch)
                break
            except AcceptanceError as e:
                said = str(e)
                named = [b for b in batch if b[0] in said or b[0].rsplit("/", 1)[0] in said]
                if not named:
                    bad.append(f"{batch}: refused, and not by name: {e}")
                    break
                refused += 1
                batch.remove(named[0])
        if not batch or bad:
            continue
        for rid, (owed, _, row) in before.items():
            now = after.get(rid)
            why = (
                "is gone" if now is None
                else "is owed no more" if owed and not now[0]
                else "is another, and not contested" if now[2] != row and not now[1]
                else None
            )  # fmt: skip
            if why is not None:
                each = [(scenario(path), f"{path} {what}") for path, what, _ in batch]
                theirs = [edit for (whose, k), edit in each if k == rid[-1] or whose == "legacy"]
                bad.append(f"{rid} {why}, by one of: {theirs}")
    assert tried > 40 and refused <= tried / 4, refused  # noqa: PLR2004
    assert not bad, f"{len(bad)}, of {tried} edits:\n" + "\n".join(bad)
