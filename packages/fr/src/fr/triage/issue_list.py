"""The Issues page's one list and its two sides (spec 2027-01-batch-issue-filters R1-R8, R14).

- **`issue_group`** decides the one group of the list an issue's row is in, by R2's order: awaiting
  live, debt (owed, or a debt report), judged a duplicate, parked while open, its tier, unranked
  while open and admitted, other. A group is named by its fold's id, which its row carries as
  `data-list`. **`issue_state`** is an issue's state (R5). Both are pure, and read the sets of
  `fr.triage.sets`, the one place each is defined.
- **`parking_reason`** is what a parked issue's row says of why (R6): the ranking's note, else its
  detail, else that no reason was recorded. fr never words, sorts or guesses one.
- **`issue_values`** are the filter values a row carries (R7).
- **The two sides**: the filters, groupings, sorts and built-in views of Issues and Pull
  requests, and the starting filter of Issues.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import TYPE_CHECKING

from fr.triage.filters import NOT_SET, Dimension, View, value_id
from fr.triage.sets import is_awaiting_live, is_debt_digest, is_owed, is_set_apart
from fr.triage.stage import IN_FLIGHT, STAGES
from fr.triage.views import CX_RANK, SEVERITY_RANK

if TYPE_CHECKING:
    from fr.triage.model import Facts, Issue, Judgement, Judgements

UNRANKED = "backlog-tier-unranked"
PARKED = "parked"
AWAITING = "awaiting-live"
DUPLICATES = "duplicates"
DEBT = "issue-debt"
OTHER = "other-issues"
"""The groups of the list other than a tier, by the id of their fold (R2). `parked` and
`awaiting-live` keep the ids of the sections they were."""

LIST = "backlog-by-tier"
"""The id of the list's own fold, the one that stood as "Backlog by tier"."""


def tier_list(n: int) -> str:
    """The id of tier *n*'s group."""
    return f"backlog-tier-{n}"


DONE = frozenset({"closed", "merged"})
UNTOUCHED = frozenset({"backlog", "blocked"})


def issue_state(issue: Issue) -> str:
    """Awaiting live (open, waiting for its live walk), else done (its stage is closed or merged:
    an open issue's is merged only when a pull request that names it merged and no sub-issue of
    it is unfinished), else not done (R5)."""
    if is_awaiting_live(issue):
        return "awaiting-live"
    return "done" if issue.stage in DONE else "not-done"


def is_parked(issue: Issue, judgement: Judgement | None) -> bool:
    """Whether the ranking judged *issue* parked and it is open (R6)."""
    return judgement is not None and judgement.kind == "parked" and issue.state == "open"


def parking_reason(issue: Issue, judgement: Judgement | None) -> tuple[str, str] | None:
    """Why a parked issue is parked, in the ranking's own words: `("note", text)`, else
    `("detail", text)`, else `("none", "")`; None for an issue that is not parked (R6)."""
    if judgement is None or not is_parked(issue, judgement):
        return None
    note, detail = judgement.note.strip(), judgement.detail.strip()
    if note:
        return "note", note
    if detail:
        return "detail", detail
    return "none", ""


def issue_group(
    issue: Issue, judgement: Judgement | None, facts: Facts, tiers: Collection[int]
) -> str:
    """The group of the list *issue* is in: the first of R2's order that applies. *tiers* are
    the tiers the ranking holds; a judgement of another tier is in no tier."""
    if is_awaiting_live(issue):
        return AWAITING
    if is_owed(issue) or is_debt_digest(issue, facts):
        return DEBT
    if judgement is not None and judgement.duplicate_of:
        return DUPLICATES
    if is_parked(issue, judgement):
        return PARKED
    if judgement is not None:
        return tier_list(judgement.tier) if judgement.tier in tiers else OTHER
    if issue.state == "open" and not is_set_apart(issue, facts):
        return UNRANKED
    return OTHER


def repo_value(repo: str) -> str:
    """A repository as a value id."""
    return repo.lower()


def issue_values(
    issue: Issue,
    judgement: Judgement | None,
    facts: Facts,
    *,
    group: str,
    duplicates: bool,
    possible: bool,
    several: bool,
) -> dict[str, list[str]]:
    """The values an issue's row carries for each filter of the Issues side (R7). *group* is its
    `issue_group`; *duplicates*: other issues are judged duplicates of it; *possible*: the
    engine proposes it as a possible duplicate; *several*: the scope has several repos."""
    j = judgement
    reason = parking_reason(issue, j)
    dupes = [
        v
        for v, on in (
            ("judged", bool(j and j.duplicate_of)),
            ("has", duplicates),
            ("possible", possible),
        )
        if on
    ]
    debt = [
        v for v, on in (("owed", is_owed(issue)), ("report", is_debt_digest(issue, facts))) if on
    ]
    tier = str(j.tier) if j else "unranked" if group == UNRANKED else NOT_SET[0]
    values: dict[str, list[str]] = {
        "state": [issue_state(issue)],
        "stage": [issue.stage],
        "tier": [tier],
        "size": [j.cx if j and j.cx != "-" else NOT_SET[0]],
        "severity": [(j.severity if j else None) or NOT_SET[0]],
        "theme": [value_id(j.theme) if j and j.theme else NOT_SET[0]],
        "kind": [(j.kind if j else None) or NOT_SET[0]],
        "parked": ["no" if reason is None else "no-reason" if reason[0] == "none" else "reason"],
        "duplicates": dupes or ["none"],
        "debt": debt or ["none"],
        "verified": ["yes" if j and j.verified else "no"],
    }
    if several:
        values["repo"] = [repo_value(issue.repo)]
    return values


def order_attrs(judgement: Judgement | None, filed: str) -> dict[str, str]:
    """What the sorts of the Issues side read beside `data-order` and `data-num`."""
    cx = judgement.cx if judgement else "-"
    severity = judgement.severity if judgement else None
    return {
        "data-cxrank": str(CX_RANK[cx]),
        "data-sev": str(SEVERITY_RANK.get(severity or "", 0)),
        "data-filed": filed,
    }


SIZES = tuple(s for s in CX_RANK if s != "-")
SEVERITY_ORDER = tuple(sorted(SEVERITY_RANK, key=SEVERITY_RANK.__getitem__, reverse=True))
CI_VALUES = (("pass", "passing"), ("pending", "pending"), ("fail", "failing"))
STATES = (("not-done", "not done"), ("awaiting-live", "awaiting live"), ("done", "done"))


def repo_dim(repos: Sequence[str]) -> Dimension:
    """The repo filter of a scope of several repos."""
    return Dimension(
        "repo", "Repo", tuple((repo_value(r), r) for r in sorted(set(repos), key=str.lower))
    )


def issue_dims(judgements: Judgements, repos: Sequence[str]) -> tuple[Dimension, ...]:
    """The Issues side's filters (R5, R7): state, stage, tier, size, severity, theme, kind,
    parked, duplicates, debt, verified, and repo in a scope of several."""
    themes = sorted({j.theme for j in judgements.issues.values() if j.theme}, key=str.lower)
    tiers = sorted(judgements.tiers, key=lambda t: t.n)
    dims = [
        Dimension("state", "State", STATES),
        Dimension("stage", "Stage", tuple((s, s) for s in STAGES)),
        Dimension(
            "tier", "Tier",
            (("unranked", "unranked"), *((str(t.n), f"Tier {t.n} · {t.title}") for t in tiers),
             NOT_SET),
        ),
        Dimension("size", "Size", (*((s, s) for s in SIZES), NOT_SET)),
        Dimension("severity", "Severity", (*((s, s) for s in SEVERITY_ORDER), NOT_SET)),
        Dimension("theme", "Theme", (*((value_id(t), t) for t in themes), NOT_SET)),
        Dimension("kind", "Kind", (("defect", "defect"), ("feature", "feature"),
                                   ("parked", "parked"), NOT_SET)),
        Dimension("parked", "Parked", (("reason", "with a reason"),
                                       ("no-reason", "no reason recorded"), ("no", "not parked"))),
        Dimension("duplicates", "Duplicates", (("judged", "judged a duplicate"),
                                               ("has", "has judged duplicates"),
                                               ("possible", "possible duplicate"),
                                               ("none", "none"))),
        Dimension("debt", "Debt", (("owed", "owed"), ("report", "debt report"), ("none", "none"))),
        Dimension("verified", "Verified", (("yes", "verified in code"), ("no", "not verified"))),
    ]  # fmt: skip
    if len(set(repos)) > 1:
        dims.append(repo_dim(repos))
    return tuple(dims)


def pr_dims(repos: Sequence[str]) -> tuple[Dimension, ...]:
    """The Pull requests side's filters (R7): CI, merge conflicts, and repo in a scope of
    several."""
    dims = [
        Dimension("ci", "CI", CI_VALUES),
        Dimension("conflicts", "Merge conflicts", (("yes", "conflicts"), ("no", "no conflicts"))),
    ]
    if len(set(repos)) > 1:
        dims.append(repo_dim(repos))
    return tuple(dims)


def issue_groups(repos: Sequence[str]) -> tuple[tuple[str, str], ...]:
    """The Issues side's groupings (R3), the first the default: `tier` is the list itself."""
    several = (("repo", "Repo"),) if len(set(repos)) > 1 else ()
    return (
        ("tier", "Tier"), ("state", "State"), ("stage", "Stage"), ("theme", "Theme"),
        ("severity", "Severity"), ("size", "Size"), ("kind", "Kind"), *several, ("none", "None"),
    )  # fmt: skip


def pr_groups(repos: Sequence[str]) -> tuple[tuple[str, str], ...]:
    """The Pull requests side's groupings (R3), the first the default."""
    several = (("repo", "Repo"),) if len(set(repos)) > 1 else ()
    return (("none", "None"), ("ci", "CI"), ("conflicts", "Merge conflicts"), *several)


ISSUE_SORTS = (
    ("priority", "priority"),
    ("cheap", "cheapest first"),
    ("oldest", "oldest"),
    ("number", "number"),
    ("severity", "most severe"),
    ("newest", "newest"),
)
"""The Issues side's sort orders (R4), the first the default."""

PR_SORTS = (("listed", "as listed"), ("oldest", "oldest"), ("number", "number"))
"""The Pull requests side's sort orders (R4), the first the default."""

ISSUE_VIEWS = (
    View("Not done", (("state", ("not-done",)),)),
    View("Awaiting live", (("state", ("awaiting-live",)),)),
    View("Parked", (("parked", ("reason", "no-reason")),)),
    View("Duplicates", (("duplicates", ("judged",)),)),
    View("Debt", (("debt", ("owed", "report")),)),
    View("Done", (("state", ("done",)),)),
    View("In flight", (("stage", tuple(s for s in STAGES if s in IN_FLIGHT)),)),
    View("Untouched", (("stage", tuple(s for s in STAGES if s in UNTOUCHED)),)),
    View("Verified", (("verified", ("yes",)),)),
    View("XS and S", (("size", ("XS", "S")),)),
)
"""The Issues side's built-in views (R14), each selecting nothing else."""

PR_VIEWS = (
    View("Red CI", (("ci", ("fail",)),)),
    View("Conflicts", (("conflicts", ("yes",)),)),
)
"""The Pull requests side's built-in views (R14)."""

START = (("state", ("not-done", "awaiting-live")),)
"""The Issues side's starting filter (R5): used only while neither the address nor the
browser's memory holds a choice."""

SIDES = (("issues", "Issues"), ("prs", "Pull requests"))
"""The two sides of the Issues page, the first the default (R1)."""

PR_STORE = "prs:"
"""What the Pull requests side's storage keys add after the page's (R1)."""
