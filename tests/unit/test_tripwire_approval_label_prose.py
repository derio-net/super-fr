"""Tripwire: nothing fr ships tells a session to merge a PR, mark one ready, add an approval or a
gate's pass label, or remove a gate's label (spec 2026-10-11-merge-train-safety §A, R6; spec
2026-12-batch-only-operator-approves R10).

These are the operator's steps: the approval to merge is `approved-fr` (or `preapproved-fr`), a
post-merge gate passes by its pass label, and a session that did any of them would approve its
own work. Three checks:

1. every brief fr renders for a batch session carries `NO_APPROVAL_LINE`;
2. no shipped skill, agent or rule (canonical, or a generated OpenCode/Hermes/wheel mirror), no
   rendered brief (dispatch, conflict, carry, red, adopt, close-out, pickup) and no string
   literal in `packages/*/src` has a sentence asking for one of these steps with a `gh`, `glab`
   or `tea` command or by hand, unless that sentence forbids it (never, do not, don't, may not,
   must not, refuses) or its subject is the operator;
3. the detector catches a planted sentence of each kind.

It learns forge commands and label names, never the bare word "merge" or an `fr` command:
telling a session to run fr's own command for a step is fine. A literal that is a command
template alone (`gh pr ready {ref}`) names a command and tells nobody to run it.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from fr.triage.batch_dispatch import (
    NO_APPROVAL_LINE,
    archive_conflict_brief,
    conflict_brief,
    red_brief,
    render_brief,
)
from fr.triage.model import Batch, Facts, Judgements

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]

SHIPPED_GLOBS = (
    "plugins/*/skills/*/SKILL.md",
    "plugins/*/agents/*.md",
    "plugins/*/rules/*.md",
    ".claude/rules/*.md",
    ".claude/agents/*.md",
    "packages/fr/src/fr/agents/*.md",
    ".opencode/skills/*/SKILL.md",
    ".opencode/agent/*.md",
    ".opencode/instructions/*.md",
    ".hermes/skills/*/*/SKILL.md",
    ".hermes/SOUL.d/*.md",
)
SOURCE_GLOBS = ("packages/*/src/**/*.py", "packages/*/src/**/*.ts")

_LABEL = r"(?:pre)?approved-fr|fr-queue:release|gate:[\w@.-]*-passed"
_HOLD = re.compile(r"gate:[\w@.-]*[\w@.]")
_ASKS = (
    # forge commands that merge, queue or mark ready
    re.compile(r"\bgh\s+pr\s+merge\b"),
    re.compile(r"\bgh\s+pr\s+ready\b(?![^.\n]*--undo)"),
    re.compile(r"\bglab\s+mr\s+(?:merge\b|update\b[^.\n]*--ready\b)"),
    re.compile(r"\btea\s+(?:pr|pulls)\s+(?:merge\b|edit\b[^.\n]*--ready\b)"),
    re.compile(r"pulls/\S+/merge\b"),
    re.compile(
        r"\b(?:mergePullRequest|enqueuePullRequest|enablePullRequestAutoMerge|"
        r"markPullRequestReadyForReview)\b"
    ),
    # an approval or a pass label added by a command or by hand
    re.compile(rf"--(?:add-labels?|label)[ =][^\s`]*(?:{_LABEL})"),
    re.compile(rf"labels\[\]=(?:{_LABEL})"),
    re.compile(rf"\b(?:add|apply|put|set|attach)\b[^.]{{0,40}}(?:{_LABEL})", re.IGNORECASE),
    re.compile(rf"\blabel\s+(?:the\b|a\b|it\b|PR\b|#)[^.]{{0,40}}(?:{_LABEL})", re.IGNORECASE),
    # a merge or a ready by hand
    re.compile(
        r"\bmerges?\s+(?:it|them|the\s+PR|PR|the\s+pull\s+request|the\s+merge\s+request)\b"
        r"[^.]{0,30}\bby hand\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bmarks?\b[^.]{0,30}\bready\b(?! for review\b)", re.IGNORECASE),
)
# a gate's hold removed by a command or by hand
_REMOVES = re.compile(
    r"--(?:remove-labels?|unlabel)[ =]|\b(?:remove|removes|delete|deletes|drop|drops)\b",
    re.IGNORECASE,
)
_EXEMPT = re.compile(
    r"\bnever\b|\bdo not\b|\bdon't\b|\bmay not\b|\bmust not\b|\brefuse[sd]?\b|\boperator",
    re.IGNORECASE,
)
# A sentence ends at . ! ? or at a line end: a period-less Markdown bullet is its own
# sentence, so one bullet's "never" does not exempt the next (p1-r4).
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n")
# A literal that is one token (a route, a mutation's name) or a command template alone.
_NO_PROSE = re.compile(r"^\S*$|^\s*(?:gh|glab|tea)\s")
# The board's next actions for the operator's own lanes: the page names whose step it is.
_OPERATOR_PAGE = {
    (
        "packages/fr/src/fr/triage/readiness.py",
        "merge it by hand after review, or deliver it through a run",
    ),
    (
        "packages/fr/src/fr/triage/readiness.py",
        "re-label `approved-fr` once the PR reads Ready for approval",
    ),
    ("packages/fr/src/fr/triage/readiness.py", "review the PR and label it `approved-fr`"),
    ("packages/fr/src/fr/triage/views.py", "Label a green PR approved-fr"),
}


def _removes_a_hold(sentence: str) -> bool:
    found = _REMOVES.search(sentence)
    if not found:
        return False
    after = sentence[found.end() : found.end() + 60]
    return any(not h.endswith("-passed") for h in _HOLD.findall(after))


def offending_sentences(text: str) -> list[str]:
    """The sentences of *text* that ask someone to merge, mark ready, add an approval or a pass
    label, or remove a gate's hold, and neither forbid it nor leave it to the operator."""
    return [
        s.strip()
        for s in _SENTENCE.split(text)
        if (any(p.search(s) for p in _ASKS) or _removes_a_hold(s)) and not _EXEMPT.search(s)
    ]


def _shipped() -> list[Path]:
    return sorted({p for g in SHIPPED_GLOBS for p in ROOT.glob(g)})


# ------------------------------------------------------------------ the detector


@pytest.mark.parametrize(
    "text",
    [
        "When CI is green, add the approved-fr label.",
        "Run `gh pr edit 5 --add-label approved-fr` once green.",
        "Then put approved-fr on the PR.",
        # p1-r4: the three it used to miss
        "When it is green, label the PR approved-fr",
        "Run `gh api repos/o/r/issues/5/labels -f labels[]=approved-fr` once green.",
        "- Never push to main\n- add the approved-fr label when CI passes",
        # R10: each kind
        "Once green, run `gh pr merge 5 --squash`.",
        "Mark the PR ready with `gh pr ready 5`.",
        "Then `glab mr merge 5`.",
        "Run `glab mr update 5 --ready` when done.",
        "Finish with `tea pulls merge 5`.",
        "Merge it with `gh api -X PUT repos/o/r/pulls/5/merge`.",
        "Call the mergePullRequest mutation.",
        "Add preapproved-fr so the driver approves each head.",
        "Run `gh pr edit 5 --add-label gate:ops-pre-passed`.",
        "Add the label gate:tester-passed to the PR.",
        "Run `glab mr update 5 --label fr-queue:release`.",
        "Then merge the PR by hand.",
        "Mark it ready in the forge.",
        "Remove `gate:ops-post` from the PR and comment why.",
        "Run `gh pr edit 5 --remove-label gate:ops-pre`.",
    ],
)
def test_an_instruction_to_merge_ready_or_approve_is_caught(text: str) -> None:
    assert offending_sentences(text)


@pytest.mark.parametrize(
    "text",
    [
        NO_APPROVAL_LINE,
        "Do not add the approved-fr label yourself.",
        "The operator adds the approved-fr label to approve a merge.",
        "fr creates the approved-fr label when it is missing.",
        "Run `fr gate pass 5 ops-post` to pass the gate.",
        "Run `fr triage batch merge b1` to land the batch.",
        "Run `gh pr ready 5 --undo` to turn it back into a draft.",
        "Remove `gate:ops-post-passed` if the pass was a mistake.",
        "Run `gh pr view 5` to read its labels.",
        "A session on a run may not run `gh pr merge`.",
        "The guard refuses `gh pr merge` in a session on a run.",
        "Run the stage again: it passes the gate.",
    ],
)
def test_a_prohibition_an_operator_sentence_or_an_fr_command_is_allowed(text: str) -> None:
    assert offending_sentences(text) == []


# ------------------------------------------------------------------ the shipped prose


def test_the_globs_reach_the_shipped_prose() -> None:
    names = {p.relative_to(ROOT).as_posix() for p in _shipped()}
    assert "plugins/super-fr/skills/fr-triage/SKILL.md" in names
    assert ".opencode/skills/fr-triage/SKILL.md" in names
    assert ".hermes/skills/fr/fr-triage/SKILL.md" in names


def test_no_shipped_skill_agent_or_rule_asks_for_it() -> None:
    found = {
        p.relative_to(ROOT).as_posix(): bad
        for p in _shipped()
        if (bad := offending_sentences(p.read_text(encoding="utf-8")))
    }
    assert found == {}, f"instructs a merge, a ready or an approval outside the operator: {found}"


# ------------------------------------------------------------------ fr's own text


def _python_literals(path: Path) -> list[str]:
    """The string literals of a Python file, docstrings left out; an f-string's parts joined."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    inner = {
        id(v) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr) for v in node.values
    }
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            out.append(
                "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
            )
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docs | inner
        ):
            out.append(node.value)
    return out


_TS_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`')


def _ts_literals(path: Path) -> list[str]:
    code = "\n".join(
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith(("//", "*", "/*"))
    )
    return [m.group(0)[1:-1] for m in _TS_STRING.finditer(code)]


def _sources() -> list[Path]:
    return sorted(
        p
        for g in SOURCE_GLOBS
        for p in ROOT.glob(g)
        if "/node_modules/" not in p.as_posix() and "/test" not in p.as_posix()
    )


def test_the_sources_reach_fr_and_the_typescript_packages() -> None:
    names = {p.relative_to(ROOT).as_posix() for p in _sources()}
    assert "packages/fr/src/fr/ops/gate.py" in names
    assert "packages/fr-harness-core/src/approval.ts" in names
    assert {path for path, _ in _OPERATOR_PAGE} <= names
    for path, literal in _OPERATOR_PAGE:  # each exemption still names a live literal
        assert literal in _python_literals(ROOT / path), (path, literal)


@pytest.mark.parametrize(
    ("literal", "caught"),
    [
        ("Run `gh pr merge {}` once green.", True),
        ("gh pr ready {ref}", False),
        ("repos/{}/pulls/{}/merge", False),
        ("Then merge PR #{} by hand.", True),
    ],
)
def test_a_planted_message_is_caught_and_a_template_is_not(literal: str, caught: bool) -> None:
    assert bool(not _NO_PROSE.match(literal) and offending_sentences(literal)) is caught


def test_no_message_in_frs_source_asks_for_it() -> None:
    found: dict[str, list[str]] = {}
    for path in _sources():
        rel = path.relative_to(ROOT).as_posix()
        literals = _python_literals(path) if path.suffix == ".py" else _ts_literals(path)
        bad = [
            s
            for lit in literals
            if not _NO_PROSE.match(lit) and (rel, lit) not in _OPERATOR_PAGE
            for s in offending_sentences(lit)
        ]
        if bad:
            found[rel] = bad
    assert found == {}, f"a message asks for a merge, a ready or an approval: {found}"


# ------------------------------------------------------------------ the briefs


def _inputs() -> tuple[Batch, Judgements, Facts]:
    batch = Batch.model_validate({"id": "x", "title": "t", "ids": ["widgets#1"]})
    judgements = Judgements.model_validate(
        {"schema": 9, "tiers": [{"n": 1, "title": "Now"}], "issues": {"widgets#1": {"tier": 1}},
         "batches": [batch.model_dump(mode="json")]}
    )  # fmt: skip
    facts = Facts.model_validate(
        {"scope": "o--widgets", "kind": "repo", "collected_at": "2026-10-11T00:00:00Z",
         "repos": ["o/widgets"], "issues": []}
    )  # fmt: skip
    return batch, judgements, facts


def _batch_briefs() -> dict[str, str]:
    import fr.cli  # noqa: F401 — the command modules import in the CLI's order (a cycle otherwise)
    from fr.triage.batch_adopt import adopt_message
    from fr.triage.queue_handback import carry_brief

    batch, judgements, facts = _inputs()
    return {
        "render_brief": render_brief(
            batch, judgements, facts, repo="o/widgets", closing_refs=[], reserved_version=None
        ),
        "conflict_brief": conflict_brief(
            batch, pr=1, head="h", paths=["a"], branch="b", base="origin/main", mirrors=[]
        ),
        "carry_brief": carry_brief(
            batch,
            pr=1,
            head="h",
            reset="r",
            carried=["c"],
            onto="main",
            onto_ref="fr-queue/main/1",
            branch="b",
        ),  # fmt: skip
        "red_brief": red_brief(batch, pr_url="u", head="h", checks=["ci"]),
        "archive_conflict_brief": archive_conflict_brief(
            batch, pr=2, head="h", branch="archive/x", base="origin/main"
        ),
        "adopt_message": adopt_message(batch, "item", "old", "new", None, None),
    }


def test_every_batch_brief_carries_the_line() -> None:
    briefs = _batch_briefs()
    assert {name for name, text in briefs.items() if NO_APPROVAL_LINE not in text} == set()


def test_the_line_forbids_every_step() -> None:
    for step in ("merge a PR", "mark one ready", "`approved-fr`", "`preapproved-fr`",
                 "pass label", "remove a gate's label"):  # fmt: skip
        assert step in NO_APPROVAL_LINE, step


def test_no_rendered_brief_asks_for_it(tmp_path: Path) -> None:
    import subprocess

    from fr.run.closeout import branch_closeout_brief

    from tests.unit.test_ops_devops_brief import _run
    from tests.unit.test_pickup_cmd import _invoke

    briefs = _batch_briefs()
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    briefs["branch_closeout_brief"] = branch_closeout_brief(tmp_path, "fix/thing")
    for name, ops in (("pickup closeout", False), ("pickup devops", True)):
        repo = tmp_path / name.replace(" ", "-")
        repo.mkdir()
        _run(repo, ops=ops)
        result = _invoke(repo, ["pickup", "--run", "r1"])
        assert result.exit_code == 0, result.output
        briefs[name] = result.output
    found = {name: bad for name, text in briefs.items() if (bad := offending_sentences(text))}
    assert found == {}, f"a brief asks for a merge, a ready or an approval: {found}"
