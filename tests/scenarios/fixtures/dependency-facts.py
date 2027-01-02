"""Write the facts of tests/scenarios/roadmap-dependencies.sh to the path given, with the
installed candidate's own model: example-org/widgets, collected 2027-01-01 10:00 UTC. Fictional
work, one issue for each reading of a link:

- #10 the epic of chart `triage` (published index `triage`): #11 and #12 open.
- #20 the epic of chart `observe` (published index `observe`): #21 closed, its merged #121
  still holding `gate:tester`; #22 open.
- #31 and #32 open, of chart `audit`; #51 and #52 open, of the charts `loop-a` and `loop-b`.
- #40 open, the related work of `triage`; #60 open, beside #12 in a group.
- #70, of chart `probe`, is not in the facts: its state is unknown.

The indexes hold what fr publishes for those charts: a row whose target chart has an issue names
it, any other is undisclosed. Each is read only where its chart is not.
"""

import json
import sys
from pathlib import Path

from fr.triage.model import EpicIndex, EpicLink, EpicSubFeature, Facts, Issue, PullRequest

REPO = "example-org/widgets"


def issue(n: int, state: str = "open", *prs: PullRequest) -> Issue:
    return Issue(
        repo=REPO, number=n, title=f"Work {n}", state=state, author_association="OWNER",
        url=f"https://github.com/{REPO}/issues/{n}", prs=list(prs),
    )  # fmt: skip


GATED = PullRequest(
    repo=REPO, number=121, title="Probe", state="MERGED", is_draft=False,
    url=f"https://github.com/{REPO}/pull/121", labels=["gate:tester"],
)  # fmt: skip


def link(
    lid: str, kind: str, source: str | None, binding: bool, epic: str | None = None,
    child: str | None = None, issue_: str | None = None,
) -> EpicLink:  # fmt: skip
    return EpicLink.model_validate(
        {"id": lid, "kind": kind, "from": source, "binding": binding, "epic": epic,
         "child": child, "issue": issue_}
    )  # fmt: skip


def sub(sid: str, n: int, needs: tuple[str, ...] = ()) -> EpicSubFeature:
    return EpicSubFeature(id=sid, issue=f"#{n}", needs=list(needs))


facts = Facts(
    scope="example-org--widgets",
    kind="repo",
    collected_at="2027-01-01T10:00:00Z",
    repos=[REPO],
    issues=[
        issue(10),
        issue(11),
        issue(12),
        issue(20),
        issue(21, "closed", GATED),
        issue(22),
        issue(31),
        issue(32),
        issue(40),
        issue(51),
        issue(52),
        issue(60),
    ],  # fmt: skip
    epics={
        f"{REPO}#10": EpicIndex(
            slug="triage",
            sub_features=[sub("S1", 11), sub("S2", 12, ("S1",))],
            links=[
                link("L1", "part-of", None, False),
                link("L2", "needs", "S2", True, "#20", "S2", "#22"),
                link("L3", "needs", "S1", True, "#20", "S1", "#21"),
                link("L4", "needs", "S1", True),
                link("L5", "needs", "S2", True),
                link("L6", "needs", "S1", False, "#20", "S2", "#22"),
                link("L7", "needs", "S2", True),
                link("L8", "needs", "S1", True),
                link("L9", "related", None, False, issue_="#40"),
            ],
        ),
        f"{REPO}#20": EpicIndex(
            slug="observe",
            sub_features=[sub("S1", 21), sub("S2", 22)],
            links=[link("L1", "part-of", None, False), link("L2", "needs", "S2", True)],
        ),
    },
)
Path(sys.argv[1]).write_text(json.dumps(facts.to_json(), indent=1), encoding="utf-8")
