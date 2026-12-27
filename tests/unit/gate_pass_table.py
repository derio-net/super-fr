"""One table of merged PRs and which of their post-merge pass labels count (spec
2026-12-batch-only-operator-approves R7): `fr.triage.ops_pre_pass.vouched_passes` and the
release checker's `scripts/release_forge.py` are both held to it."""

from __future__ import annotations

from dataclasses import dataclass, field

DIGEST = "d" * 64
NO_USER = "gh: Not Found (HTTP 404)"
RATE_LIMIT = "gh: API rate limit exceeded for user ID 14049821. (HTTP 403)"
"""A permission read that fails in a way that proves nothing, though its text holds "404"."""


def marker(gate: str, rest: str = "") -> str:
    return f"<!-- fr:gate-pass {gate}{rest} -->\nThe **{gate}** gate passed: walked"


@dataclass(frozen=True)
class Row:
    """A merged PR: its labels, who last added each one, its comments `(author, body)`, the
    permission of each login (or the text `gh` fails its read with), whether `forge.comments` is
    off, and the passes that count, None when that is unknown."""

    labels: tuple[str, ...]
    adders: dict[str, str]
    comments: tuple[tuple[str, str], ...]
    counted: tuple[str, ...] | None
    perms: dict[str, str] = field(default_factory=lambda: {"op": "write", "bot": "write"})
    comments_off: bool = False
    associations: dict[str, str] = field(default_factory=dict)
    """A comment author's association with the repo; MEMBER when not named."""
    apps: tuple[str, ...] = ()
    """The comment authors that are GitHub Apps: REST spells one `x[bot]`, GraphQL a bare `x`
    with the account's type beside it."""
    events: tuple[tuple[str, str, str, str], ...] = ()
    """`(event, label, actor, at)` in the forge's list order, in place of *adders*."""


ROWS: dict[str, Row] = {
    "label and comment": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"},
        (("op", marker("tester", " walks=ran")),), ("gate:tester-passed",),
    ),
    "another login wrote the comment": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"},
        (("bot", marker("tester")),), ("gate:tester-passed",),
    ),
    "a hand-swapped label": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"}, (), (),
    ),
    "a comment for another gate": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"},
        (("op", marker("ops-post")),), (),
    ),
    "an environment's pass is its own": Row(
        ("gate:ops-post@prod-passed", "gate:ops-post@stage-passed"),
        {"gate:ops-post@prod-passed": "op", "gate:ops-post@stage-passed": "op"},
        (("op", marker("ops-post@stage")), ("op", marker("ops-post"))),
        ("gate:ops-post@stage-passed",),
    ),
    "an old gate name": Row(
        ("gate:devops-passed", "gate:ops-post@prod-passed"),
        {"gate:devops-passed": "op", "gate:ops-post@prod-passed": "op"},
        (("op", marker("ops-post")), ("op", marker("devops@prod"))),
        ("gate:devops-passed", "gate:ops-post@prod-passed"),
    ),
    "walks owed and a qualified pass": Row(
        ("gate:tester-passed", "gate:ops-post-passed"),
        {"gate:tester-passed": "op", "gate:ops-post-passed": "op"},
        (
            ("op", marker("tester", " walks=owed tracker=o/r#5")),
            ("op", marker("ops-post", f" walks=ran run=r1 landing=abcdef0 obligations={DIGEST}")),
        ),
        ("gate:tester-passed", "gate:ops-post-passed"),
    ),
    "a comment by a login without write access": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"},
        (("guest", marker("tester")),), (), perms={"op": "write", "guest": "triage"},
    ),
    "a marker quoted inside prose": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"},
        (("op", "As before: " + marker("tester")),), (),
    ),
    "a label added by a login without write access": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "guest"},
        (("op", marker("tester")),), (), perms={"op": "write", "guest": "triage"},
    ),
    "forge.comments off: the label alone": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"}, (), ("gate:tester-passed",),
        comments_off=True,
    ),
    "a writer's comment shown as CONTRIBUTOR": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"},
        (("op", marker("tester")),), ("gate:tester-passed",), associations={"op": "CONTRIBUTOR"},
    ),
    "a comment by a login the forge does not know, beside a writer's": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"},
        (("ghost", marker("tester")), ("op", marker("tester"))), ("gate:tester-passed",),
        perms={"op": "write", "ghost": NO_USER},
    ),
    "a comment by an app named like a writer": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "acme"},
        (("acme", marker("tester")),), (), perms={"acme": "admin"}, apps=("acme",),
    ),
    "a permission read the rate limit refused": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "op"},
        (("op", marker("tester")),), None, perms={"op": RATE_LIMIT},
    ),
    "a label added by a login the forge does not know": Row(
        ("gate:tester-passed",), {"gate:tester-passed": "ghost"},
        (("op", marker("tester")),), (), perms={"op": "write", "ghost": NO_USER},
    ),
    "label events out of time order": Row(
        ("gate:tester-passed",), {},
        (("op", marker("tester")),), ("gate:tester-passed",),
        perms={"op": "write", "guest": "triage"},
        events=(("labeled", "gate:tester-passed", "op", "2026-12-02T00:00:00Z"),
                ("labeled", "gate:tester-passed", "guest", "2026-12-01T00:00:00Z")),
    ),
}  # fmt: skip

COMMENTS_OFF = "forge:\n  comments: off\n"
