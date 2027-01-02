"""Write the facts of tests/scenarios/triage-roadmap.sh to the path given, with the installed
candidate's own model: example-org/widgets, collected 2027-01-01 10:00 UTC.

- #1-#5 open issues of the groups; #4 is the one the ranking judges parked.
- #10, a published epic (index `published`) whose complete child list is #11 (open), #12
  (closed) and #40 (open), itself a published epic (index `child-epic`), so it is part of #10.
- #21, closed: the sub-feature of the closed chart `shipped-chart`.
- #30, a published epic (index `partial`) whose child list was not read in full.
- #50, a published epic (index `empty`) with a complete, empty child list: awaiting design.
- #60, an open epic (index `wrapped`) whose only child #61 is closed.
- #99 is not in the facts.
"""

import json
import sys
from pathlib import Path

from fr.triage.model import EpicIndex, EpicSubFeature, Facts, Issue, NativeParent

REPO = "example-org/widgets"


def issue(n: int, title: str, state: str = "open", native: NativeParent | None = None) -> Issue:
    return Issue(
        repo=REPO, number=n, title=title, state=state, author_association="OWNER",
        url=f"https://github.com/{REPO}/issues/{n}", native=native,
    )  # fmt: skip


def native(state: str, children: dict[int, str], complete: bool = True) -> NativeParent:
    kids = {f"{REPO}#{n}": s for n, s in children.items()}
    return NativeParent(state=state, complete=complete, children=kids)


def index(slug: str, *rows: tuple[str, int]) -> EpicIndex:
    subs = [EpicSubFeature(id=sid, issue=f"#{n}", needs=[]) for sid, n in rows]
    return EpicIndex(slug=slug, sub_features=subs)


facts = Facts(
    scope="example-org--widgets",
    kind="repo",
    collected_at="2027-01-01T10:00:00Z",
    repos=[REPO],
    issues=[
        issue(1, "Alpha work"),
        issue(2, "Beta work"),
        issue(3, "Later work"),
        issue(4, "Parked work"),
        issue(5, "Shared neighbour"),
        issue(10, "Published epic", native=native("open", {11: "open", 12: "closed", 40: "open"})),
        issue(11, "Published child"),
        issue(12, "Published closed child", "closed"),
        issue(21, "Delivered sub-feature", "closed"),
        issue(30, "Partial epic", native=native("open", {31: "open"}, complete=False)),
        issue(31, "Partial child"),
        issue(40, "Child epic", native=native("open", {41: "open"})),
        issue(41, "Child epic's child"),
        issue(50, "Empty epic", native=native("open", {})),
        issue(60, "Wrapped epic", native=native("open", {61: "closed"})),
        issue(61, "Wrapped child", "closed"),
    ],
    epics={
        f"{REPO}#10": index("published", ("S1", 11), ("S2", 12)),
        f"{REPO}#30": index("partial", ("S1", 31)),
        f"{REPO}#40": index("child-epic", ("S1", 41)),
        f"{REPO}#50": index("empty"),
        f"{REPO}#60": index("wrapped", ("S1", 61)),
    },
)
Path(sys.argv[1]).write_text(json.dumps(facts.to_json(), indent=1), encoding="utf-8")
