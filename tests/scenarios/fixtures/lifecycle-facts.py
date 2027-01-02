"""Write the facts of tests/scenarios/roadmap-lifecycle.sh to the path given, with the installed
candidate's own model: example-org/widgets, collected 2027-01-01 10:00 UTC. Fictional work, one
issue for each reading of a stage:

- #1 open, nobody started it: Planned. #2 open, dispatched (`fr:in-progress`): Building.
- #3 open, its draft #103 at a head whose run has delivered: In review. #4 open, #104 ready.
- #5 open, its draft #105 at a head whose run cursor could not be read: Building, said so.
- #6 open, `fr:awaiting-live`: Merged, awaiting its walk. #13 open, #113 merged: Merged.
- #7 closed, #107 merged holding `gate:tester`: Merged, the gate owed.
- #8 closed, #108 merged with a counted `gate:tester-passed`: Verified.
- #9 closed, #109 merged with a `gate:tester-passed` that does not count: Merged, owed.
- #10 closed, #110 merged, its labels never read and the pass-label list of the repo cut:
  Merged, not recorded. #11 closed, #111 merged with no gate label: Merged, nothing asked.
- #12 closed with no merged pull request: Closed.
- #20 a published epic (index `inner`) whose one child #21 is dispatched; #30 a published epic
  (index `outer`) whose children are #20 and #1.
- #14, #15 and #16 are not in the facts: unknown.
"""

import json
import sys
from pathlib import Path

from fr.triage.model import (
    CursorPosition,
    EpicIndex,
    EpicSubFeature,
    Facts,
    Issue,
    NativeParent,
    PullRequest,
)

REPO = "example-org/widgets"


def pr(
    n: int, state: str = "MERGED", *, draft: bool = False, labels: list[str] | None = None,
    counted: list[str] | None = None, cursor: str | None = None, read: str | None = None,
) -> PullRequest:  # fmt: skip
    return PullRequest(
        repo=REPO, number=n, title=f"PR {n}", state=state, is_draft=draft,
        url=f"https://github.com/{REPO}/pull/{n}", labels=labels, passes_counted=counted,
        cursor=CursorPosition(run="r", step="deliver", kind=cursor) if cursor else None,  # type: ignore[arg-type]
        cursor_read=read, cursor_detail="git cannot read the head" if read == "unread" else None,  # type: ignore[arg-type]
    )  # fmt: skip


def issue(
    n: int, title: str, state: str = "open", *, labels: tuple[str, ...] = (),
    prs: tuple[PullRequest, ...] = (), native: NativeParent | None = None,
) -> Issue:  # fmt: skip
    return Issue(
        repo=REPO, number=n, title=title, state=state, labels=list(labels), prs=list(prs),
        author_association="OWNER", url=f"https://github.com/{REPO}/issues/{n}", native=native,
    )  # fmt: skip


def native(children: dict[int, str]) -> NativeParent:
    kids = {f"{REPO}#{n}": s for n, s in children.items()}
    return NativeParent(state="open", complete=True, children=kids)


def index(slug: str, *rows: tuple[str, int]) -> EpicIndex:
    subs = [EpicSubFeature(id=sid, issue=f"#{n}", needs=[]) for sid, n in rows]
    return EpicIndex(slug=slug, sub_features=subs)


facts = Facts(
    scope="example-org--widgets",
    kind="repo",
    collected_at="2027-01-01T10:00:00Z",
    repos=[REPO],
    issues=[
        issue(1, "Planned work"),
        issue(2, "Dispatched work", labels=("fr:in-progress",)),
        issue(3, "Delivered draft", prs=(pr(103, "OPEN", draft=True, labels=[],
                                             cursor="deliver-done", read="read"),)),
        issue(4, "Ready for review", prs=(pr(104, "OPEN", labels=[]),)),
        issue(5, "Draft not read", prs=(pr(105, "OPEN", draft=True, labels=[], read="unread"),)),
        issue(6, "Awaiting its walk", labels=("fr:awaiting-live",)),
        issue(7, "Gate held", "closed", prs=(pr(107, labels=["gate:tester"]),)),
        issue(8, "Gate passed", "closed",
              prs=(pr(108, labels=["gate:tester-passed"], counted=["gate:tester-passed"]),)),
        issue(9, "Pass not counted", "closed",
              prs=(pr(109, labels=["gate:tester-passed"], counted=[]),)),
        issue(10, "Labels not read", "closed", prs=(pr(110),)),
        issue(11, "Nothing asked", "closed", prs=(pr(111, labels=["ci:run"]),)),
        issue(12, "Closed by hand", "closed"),
        issue(13, "Merged, issue open", prs=(pr(113, labels=[]),)),
        issue(20, "Inner epic", native=native({21: "open"})),
        issue(21, "Inner work", labels=("fr:in-progress",)),
        issue(30, "Outer epic", native=native({20: "open", 1: "open"})),
    ],
    passed_cut={REPO: "2026-12-01T00:00:00Z"},
    epics={
        f"{REPO}#20": index("inner", ("S1", 21)),
        f"{REPO}#30": index("outer", ("S1", 20), ("S2", 1)),
    },
)  # fmt: skip
Path(sys.argv[1]).write_text(json.dumps(facts.to_json(), indent=1), encoding="utf-8")
