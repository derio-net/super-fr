"""One table of merged PRs and which of their post-merge pass labels count (spec
2026-12-batch-only-operator-approves R7): `fr.triage.ops_pre_pass.vouched_passes` and the
release checker's `scripts/release_forge.py` are both held to it."""

from __future__ import annotations

from dataclasses import dataclass, field

DIGEST = "d" * 64


def marker(gate: str, rest: str = "") -> str:
    return f"<!-- fr:gate-pass {gate}{rest} -->\nThe **{gate}** gate passed: walked"


@dataclass(frozen=True)
class Row:
    """A merged PR: its labels, who last added each one, its comments `(author, body)`, the
    permission of each login, whether `forge.comments` is off, and the passes that count."""

    labels: tuple[str, ...]
    adders: dict[str, str]
    comments: tuple[tuple[str, str], ...]
    counted: tuple[str, ...]
    perms: dict[str, str] = field(default_factory=lambda: {"op": "write", "bot": "write"})
    comments_off: bool = False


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
}  # fmt: skip

COMMENTS_OFF = "forge:\n  comments: off\n"
