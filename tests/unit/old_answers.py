"""What an fr says of a placement branch in the old layout: the rows, the debt and the gates.

`world` makes a product and its branch, with the same commit ids each time. `answers` asks the fr
that runs it, so the same questions go to the released fr and to this checkout's, which gives
them a layout (spec 2026-12-12-fr-branch-layout R17, section E). The released fr's answers are
kept in `tests/fixtures/old_layout/answers-9.2.8.json`, made from the repository's root by

    uv venv /tmp/fr9.2.8 && uv pip install --python /tmp/fr9.2.8/bin/python \\
      "git+https://github.com/derio-net/super-fr@v9.2.8#subdirectory=packages/fr"
    FR_SKIP_IDENTITY=1 HOME="$(mktemp -d)" PYTHONPATH=. /tmp/fr9.2.8/bin/python -P \\
      tests/unit/old_answers.py > tests/fixtures/old_layout/answers-9.2.8.json

fr 9.2.5 gives the same ones. With the path of a checkout it prints the answers about that.
"""

from __future__ import annotations

import dataclasses
import json
import sys
import tempfile
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tests.unit.old_branch import (
    ACC,
    DAY,
    FR,
    T0,
    Change,
    amendment,
    bookkeeping,
    commits,
    git,
    journal,
    product,
    record,
)
from tests.unit.old_branch import rows as _rows

A, B, C = "2026-12-01-a", "2026-10-01-b", "2026-10-02-c"
OWNED = f"features/moved__{B}"
MERGES = {
    f"moved/{B}": T0 - 20 * DAY, "feat/b": T0 - 19 * DAY, f"moved/{C}": T0 - 18 * DAY,
    "feat/a": T0 + 5 * DAY, "feat/w": T0 + 8 * DAY,
}  # fmt: skip
OWED = f"what: look\nwhy: later\nhow: look at it\nowed_key: spec:{A}#step1"
NOW = datetime(2026, 12, 25, tzinfo=UTC)
GATE_PASSES = (
    "schema_version: 1\npasses:\n"
    "  - {gate: tester, walks: owed, tracker: o/p#7, at: '2026-12-09T00:00:00Z', pr: 5}\n"
    "  - {gate: devops, walks: ran, at: '2026-12-09T01:00:00Z', pr: 5}\n"
    "  - {gate: tester, walks: ran, at: '2026-12-10T00:00:00Z', pr: 5}\n"
    "  - {gate: devops, walks: owed, tracker: o/p#8, at: '2026-12-10T01:00:00Z', pr: 5}\n"
)
LEDGERS = ("feat__a", f"moved__{B}", f"moved__{C}", "feat__w")


def rows(*ids: str, feature: str, changes: str = "") -> str:
    """`old_branch.rows`, each citing the spec *feature*."""
    cites = f"origin: ['spec:{feature}#R1']"
    return _rows(*ids, feature=feature, changes=changes).replace("origin: []", cites)


def spec(gates: str) -> str:
    return (
        f"# S\n\n## Verification\n\nstrategy: none\ngate: developer\n{gates}\n"
        "## Test Plan\n\n- [devops] run the op\n- [tester] click the page\n"
    )


def cursor(run: str, branch: str, spec_name: str, plan: str) -> str:
    return (
        f"run: {run}\nworkflow: fr-goal@1\nbranch: {branch}\nstarted: '2026-12-01T00:00:00+00:00'\n"
        "cursor: deliver\nsteps:\n  brainstorm:\n    state: done\n    emitted:\n"
        f"      spec: {FR}/specs/{spec_name}-design.md\n  plan:\n    state: done\n    emitted:\n"
        f"      plan: {FR}/plans/{plan}\n  deliver:\n    state: done\n"
    )


def plan(top: str, name: str, *, ticked: bool, tag: str = "agentic") -> dict[str, str]:
    at = f"{top}/{FR}/plans/{name}"
    done = "state: x\n      ticked_at: '2026-12-03T00:00:00+00:00'" if ticked else "state: ' '"
    when = "'2026-12-03T00:00:00+00:00'" if ticked else "null"
    return {
        f"{at}/_meta.yaml": f"schema_version: 2\nplan: {name}\nspec: {FR}/specs/{name}-design.md\n"
                            "target_repo: o/p\ncreated: '2026-12-01'\n",
        f"{at}/_prose.md": "# A plan\n",
        f"{at}/01.yaml": f"schema_version: 2\nphase:\n  number: 1\n  title: t\n  tag: {tag}\n"
                         "  depends_on: []\n  tracking_issue: null\n  files: []\ntasks:\n"
                         "  - number: 1\n    title: t\n    steps:\n      - id: P1.T1.S1\n"
                         "        text: do it\nstate:\n  steps:\n    P1.T1.S1:\n      "
                         f"{done}\n  completion:\n    at: {when}\n",
    }  # fmt: skip


def said(eid: str, title: str, kind: str = "discovery", scope: str = "spec") -> str:
    return (
        f"\n<!-- fr:journal kind={kind} scope={scope} id={eid} created=2026-12-10T10:00:00+00:00 "
        f"-->\n### {eid} · {kind} · {title}\n\nSaid.\n"
    )


def walked(row: str) -> str:
    """An amendment that gives *row* a passing walk."""
    return (
        f"  - row: {row}\n    base: 0\n    why: w\n    op: set-status\n    status: walked\n"
        "    notes: seen\n    walk:\n      strategy: live\n      harness: h\n      model: m\n"
        "      outcome: pass\n      at: '2026-12-10T00:00:00Z'\n      evidence: e\n"
    )


def world(repo: Path, without: Mapping[str, str | None] | None = None) -> None:
    """A product at *repo* whose pushed branch `fr` holds one of each thing that decides a row,
    a debt line or a gate. *without*: as in `old_branch.old_branch`."""
    facts = product(repo, MERGES)

    def book(top: str, branch: str, *, moved: bool = False) -> dict[str, str]:
        out = bookkeeping(top, branch, facts[branch], merged=moved)
        if moved:
            out[f"{top}/merged.yaml"] += "  moved: true\n"
        return out

    gated = "- rt: live — walk it\ngate: rt=tester\n- rd: live — walk it\ngate: rd=devops\n"
    a = "features/feat__a"
    changes: list[Change] = [
        # what `fr placement move` made, one commit for each directory
        (T0 - 20 * DAY, {**book(OWNED, f"moved/{B}", moved=True),
              f"{OWNED}/{FR}/specs/{B}-design.md": spec("- b1: live — walk it\ngate: b1=tester\n"),
              f"{OWNED}/{ACC}/features/{B}.yaml": rows("b1", "b2", feature=B)}),
        (T0 - 19 * DAY, {**book("features/feat__b", "feat/b", moved=True),
                   f"features/feat__b/{FR}/runs/r-b.yaml": cursor("r-b", "feat/b", B, B),
                   **plan("features/feat__b", B, ticked=True)}),
        (T0 - 18 * DAY, {**book(f"features/moved__{C}", f"moved/{C}", moved=True),
                    f"features/moved__{C}/{FR}/specs/{C}-design.md":
                        spec("- c1: live — walk it\ngate: c1=tester\n"),
                    f"features/moved__{C}/{ACC}/features/{C}.yaml": rows("c1", feature=C)}),
        (T0 + DAY, {f"epics/{FR}/epics/big.md": "# big\n",
                    f"epics/{FR}/journals/epics/big.md": journal("big", "e1")}),
        (T0 + 2 * DAY, {**book(a, "feat/a"),
                        f"{a}/{FR}/specs/{A}-design.md": spec(gated),
                        f"{a}/{FR}/runs/r-a.yaml": cursor("r-a", "feat/a", A, A),
                        **plan(a, A, ticked=False, tag="manual"),
                        f"{a}/{FR}/plans/{A}/ops.yaml":
                            "schema_version: 3\nops:\n  - id: k\n    summary: s\n"
                            "    phase: post-merge\n    check: proof\n    commands: [look]\n",
                        f"{a}/{FR}/journals/plans/{A}.md": journal(A, "one"),
                        f"{a}/{FR}/journals/specs/{A}.md": journal(A, "two", scope="spec")
                            + said("owed-it", "someone must look", "owed").replace("Said.", OWED),
                        f"{a}/{ACC}/features/{A}.yaml": rows("ra", "rb", "rt", "rd", feature=A)}),
        (T0 + 3 * DAY, {**book("features/feat__w", "feat/w"),
                        f"features/feat__w/{FR}/specs/2026-12-03-w-design.md": "# W\n",
                        f"features/feat__w/{ACC}/features/2026-12-03-w.yaml":
                            rows("rw", feature="2026-12-03-w", changes=amendment(
                                "ra", "set-status", status="unwired", notes="w said")
                                + amendment("rb", "retire", notes="w said"))}),
        # feat/a merged on day 5: a row written down since is none of what merged
        (T0 + 6 * DAY, {f"{a}/{ACC}/features/{A}.yaml":
                            rows("ra", "rb", "rt", "rd", "late", feature=A)}),
        (T0 + 7 * DAY, {f"ledger/feat__a/{FR}/journals/specs/{A}.md":
                            f"<!-- fr:journal-schema=5 -->\n# Journal: {A}\n"
                            + said("test-plan-step-2", "step 2 ran")}),
        (T0 + 8 * DAY - 600, {f"ledger/feat__a/{ACC}/features/{A}.yaml":
                                  rows(feature=A, changes=amendment(
                                      "ra", "set-status", status="failing", notes="a said")
                                      + walked("rt"))}),
        (T0 + 9 * DAY - 60, {"features/feat__w/merged.yaml": record(facts["feat/w"])}),
        (T0 + 9 * DAY, {f"ledger/moved__{B}/{ACC}/features/{B}.yaml":
                            rows(feature=B, changes=amendment(
                                "b2", "set-status", status="unwired", notes="later")
                                + walked("b1")),
                        f"ledger/moved__{C}/{ACC}/features/{C}.yaml":
                            rows(feature=C, changes=walked("c1"))}),
        # `fr gate pass` records (R7): the latest pass of each gate decides
        (T0 + 9 * DAY + 60, {"ledger/feat__a/gate-passes.yaml": GATE_PASSES,
                             f"ledger/moved__{B}/gate-passes.yaml":
                                 "schema_version: 1\npasses:\n  - {gate: tester, walks: ran, "
                                 "at: '2026-12-10T00:00:00Z', pr: 3}\n"}),
        (T0 + 10 * DAY, {**bookkeeping("features/feat__open", "feat/open", None),
                         **plan("features/feat__open", "2026-12-11-open", ticked=False),
                         f"features/feat__open/{ACC}/features/2026-12-11-open.yaml":
                             rows("ro", feature="2026-12-11-open")}),
    ]  # fmt: skip
    without = without or {}
    given = [(when, {p: t for p, text in files.items() if (t := without.get(p, text)) is not None})
             for when, files in changes]  # fmt: skip
    commits(repo, "refs/heads/fr", given)
    config = {".fr/settings.yaml": "schema: 1\nplacement: quiet\n"}
    commits(repo, "refs/heads/fr-config", [(T0, config)])
    for branch in ("fr", "fr-config"):
        git(repo, "update-ref", f"refs/remotes/origin/{branch}", f"refs/heads/{branch}")
        git(repo, "update-ref", "-d", f"refs/heads/{branch}")
    git(repo, "remote", "add", "origin", str(repo.parent / "nowhere.git"))
    git(repo, "checkout", "-q", "-b", "feat/reader", "main")


def _plain(value: Any) -> Any:
    if isinstance(value, set | frozenset):
        return sorted(map(str, value))
    return json.loads(json.dumps(value, default=str))


def _passes(root: Path, layout: Any, fid: str) -> Any:
    """What the close-out takes from *fid*'s gate passes: the owed gates, each with its
    tracker, and every gate with a pass."""
    from fr.artifacts.view import view_for
    from fr.closeout import _gate_passes

    try:
        if layout is None:
            owed, passed = _gate_passes(view_for(root), fid)
        else:
            from fr.verification.gate_passes import parse

            path = layout.after_merge(fid, "gate-passes")
            if not path.is_file():
                return [{}, []]
            latest = {p.gate: p for p in parse(path.read_text()).passes}
            owed = {g: p.tracker for g, p in latest.items() if p.walks == "owed" and p.tracker}
            passed = frozenset(latest)
    except Exception as e:  # noqa: BLE001 — that it refuses is an answer too
        return f"{type(e).__name__}: {e}"
    return [owed, sorted(passed)]


def answers(root: Path, layout: Any = None) -> dict[str, Any]:
    """Every field of the fold, the whole debt report, and for each run every item its
    post-merge gates hold. *layout*: where the artifacts are, for an fr that takes one."""
    from fr.acceptance.fold import effective
    from fr.artifacts.view import view_for
    from fr.debt.engine import compute
    from fr.ops.holds import gate_items
    from fr.run.model import parse_run_state
    from fr.verification.exit import run_exit

    at = {} if layout is None else {"layout": layout}
    fold = effective(root, **at)
    out = {f.name: _plain(getattr(fold, f.name)) for f in dataclasses.fields(fold)}
    out["matrix"] = {r.id: r.status for r in fold.matrix.rows}
    out["debt"] = _plain(compute(root, forge=None, now=NOW, **at).model_dump(mode="json"))
    out["gate_passes"] = {fid: _passes(root, layout, fid) for fid in LEDGERS}
    out["gates"] = {}
    out["unread"] = {}
    for kind in ("run", "run-archived"):
        # per file, as the released readers read: a file this fr cannot read (one a newer fr
        # wrote) is that file's problem, named here and compared, and the rest is read
        problems: list[Any] = []
        reader = view_for(root) if layout is None else layout
        read = reader.every(kind, problems=problems)
        for p in problems:
            why = "newer" if "upgrade" in p.why or "newer" in p.why else "unreadable"
            out["unread"][f"{kind} {p.key}"] = why
        texts = {n: t for files in read.values() for n, t in files.items()}
        for name in sorted(n for n in texts if n.endswith(".yaml") and "/" not in n):
            state = parse_run_state(texts[name])
            of = {} if layout is None else {"layout": layout.of_run(state.branch)}
            try:
                exit_ = run_exit(root, state, rows=fold, **of)
                held = {
                    gate: [list(dataclasses.astuple(i))
                           for i in gate_items(root, state, gate, exit_=exit_, **of)]
                    for gate in sorted(exit_.gates) if gate.startswith(("tester", "ops-post"))
                }  # fmt: skip
            except Exception as e:  # noqa: BLE001 — that it refuses is an answer too
                held = f"{type(e).__name__}: {e}"
            out["gates"][name] = held
    return out


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asked = Path(sys.argv[1]) if sys.argv[1:] else Path(tmp) / "work"
        if not sys.argv[1:]:
            world(asked)
        print(json.dumps(answers(asked), indent=1, sort_keys=True))
