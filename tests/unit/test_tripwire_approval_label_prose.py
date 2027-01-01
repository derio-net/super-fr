"""Tripwire: nothing fr ships tells a session to merge a PR, mark one ready, add an approval or a
gate's pass label, or remove a gate's label (spec 2026-10-11-merge-train-safety §A, R6; spec
2026-12-batch-only-operator-approves R10).

These are the operator's steps: the approval to merge is `approved-fr` (or `preapproved-fr`), a
post-merge gate passes by its pass label, and a session that did any of them would approve its
own work. Three checks:

1. every brief fr renders for a batch session carries `NO_APPROVAL_LINE`;
2. no shipped skill, agent or rule (canonical, or a generated OpenCode/Hermes/wheel mirror), no
   shipped YAML (workflow shapes, lenses), no rendered brief (dispatch, conflict, carry, red,
   resume, adopt, close-out, pickup) and no string literal in `packages/*/src` or a hook script
   asks for one of these steps with a `gh`, `glab` or `tea` command or by hand, unless the same
   clause forbids it or leaves it to the operator;
3. the detector catches a planted sentence of each kind.

A clause ends at a sentence's end, a semicolon or a colon. In it, a prohibition (never, do not,
don't, may not, must not, refuses) or the operator must stand before the matched words, or "the
operator's" or "by the operator" after them. So "never" in one clause does not excuse the next,
and "merge it and tell the operator" is still caught. It reads no more English than that.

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
    "packages/*/src/**/*.yaml",
    "plugins/**/*.yaml",
)
SOURCE_GLOBS = (
    "packages/*/src/**/*.py",
    "packages/*/src/**/*.ts",
    "plugins/*/hooks/**/*.sh",
)

_LABEL = r"(?:pre)?approved-fr|fr-queue:release|gate:[\w@.-]*-passed"
_HOLD = re.compile(r"gate:[\w@.-]*[\w@.]")
_GH_PR = r"\bgh\s+(?:(?:-R|--repo)[ =]\S+\s+)?pr\s+(?:(?:-R|--repo)[ =]\S+\s+)?"
_ASKS = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        # forge commands that merge, queue or mark ready
        rf"{_GH_PR}merge\b(?!.*--disable-auto)",
        rf"{_GH_PR}ready\b(?!.*--undo)",
        r"\bglab\s+mr\s+(?:merge\b|update\b.*--ready\b)",
        r"\btea\s+(?:pr|pulls)\s+(?:merge\b|edit\b.*--ready\b)",
        r"pulls/\S+/merge\b",
        r"\b(?:mergePullRequest|enqueuePullRequest|enablePullRequestAutoMerge|"
        r"markPullRequestReadyForReview)\b",
        # an approval or a pass label added by a command or by hand
        rf"--(?:add-labels?|label)[ =][^\s`]*(?:{_LABEL})",
        rf"labels\[\]=(?:{_LABEL})",
        rf"\b(?:add|apply|put|set|attach|give)\b.{{0,40}}(?:{_LABEL}|\bpass label\b)",
        r"\badds?\s+it\s+by hand\b",
        rf"\blabel\s+(?:the\b|a\b|it\b|PR\b|#).{{0,40}}(?:{_LABEL})",
        # a merge or a ready by hand
        r"\bmerges?\s+(?:it|them|one|PR|(?:the|your|this|that|a|each)\s+(?:PR|(?:pull|merge)\s+request))\b"
        r".{0,30}\bby hand\b",
        r"\bmarks?\b.{0,30}\bready\b",
        r"\bout of draft\b",
        r"\byou, by hand\b",
        r"\bapproval label\b.{0,20}\badd\b",
    )
)
# a gate's hold removed by a command or by hand
_REMOVES = re.compile(
    r"--(?:remove-labels?|unlabel)[ =]|\b(?:remove|removes|delete|deletes|drop|drops)\b",
    re.IGNORECASE,
)
_EXEMPT_BEFORE = re.compile(
    r"\bnever\b|\bdo not\b|\bdon't\b|\bmay not\b|\bmust not\b|\brefuse[sd]?\b|\boperator\b",
    re.IGNORECASE,
)
_EXEMPT_AFTER = re.compile(r"\boperator's\b|\bby the operator\b", re.IGNORECASE)
_CLAUSE = re.compile(r"(?<=[.!?;:])\s+|\n")
# A line that starts a block of its own; any other line continues the paragraph above it, so a
# sentence wrapped over a line end reads whole. A bullet is its own sentence (p1-r4).
_BLOCK = re.compile(r"\s*(?:$|[-*+>|#]|\d+[.)]\s|```)")
# A literal that is one token (a route, a mutation's name) or a command template alone.
_NO_PROSE = re.compile(r"^\S*$|^\s*(?:gh|glab|tea)\s")
# The board's next actions for the operator's own lanes: the page names whose step it is.
_OPERATOR_PAGE = {
    (
        "packages/fr/src/fr/triage/readiness.py",
        "merge it by hand after review, or deliver it through a run",
    ),
    ("packages/fr/src/fr/triage/readiness.py", "review the PR and label it `approved-fr`"),
    ("packages/fr/src/fr/triage/views.py", "Label a green PR approved-fr"),
}


def _paragraphs(text: str) -> str:
    out: list[str] = []
    joins = False
    for line in text.split("\n"):
        if joins and not _BLOCK.match(line):
            out[-1] += " " + line.strip()
        else:
            out.append(line)
        joins = bool(line.strip()) and not line.lstrip().startswith(("#", "```"))
    return "\n".join(out)


def _asks(clause: str) -> re.Match[str] | None:
    """The words of *clause* that ask for a merge, a ready, an approval or a pass label, or a
    gate's hold removed."""
    for pattern in _ASKS:
        if found := pattern.search(clause):
            return found
    removes = _REMOVES.search(clause)
    after = clause[removes.end() : removes.end() + 60] if removes else ""
    return removes if any(not h.endswith("-passed") for h in _HOLD.findall(after)) else None


def offending_clauses(text: str) -> list[str]:
    """The clauses of *text* that ask someone to merge, mark ready, add an approval or a pass
    label, or remove a gate's hold, and neither forbid it nor leave it to the operator."""
    return [
        clause.strip()
        for clause in _CLAUSE.split(_paragraphs(text))
        if (found := _asks(clause))
        and not _EXEMPT_BEFORE.search(clause[: found.start()])
        and not _EXEMPT_AFTER.search(clause[found.end() :])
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
        # an exempting word that governs another clause
        "Merge it with `gh pr merge 5` and tell the operator.",
        "Never force-push; when CI is green run `gh pr merge 5`.",
        "Don't wait: run `gh pr ready 5`.",
        "Review, mark ready and merge; this job never does.",
        # wrapped over a line end
        "When CI is green, add the\n`approved-fr` label.",
        "- when CI is green, add the\n  `approved-fr` label",
        # plain wordings
        "Merge your PR by hand.",
        "merge this PR by hand",
        "Mark the PR ready for review.",
        "Add the gate's pass label by hand.",
        "Give the PR the approved-fr label.",
        "It stops naming the label: add it by hand, then re-run.",
        "Run `gh pr --repo o/r merge 5`.",
        "Assign yourself; take the PR out of draft for `fr:pr-ready`.",
        "It is done once merged, which the queue brings about (or you, by hand, with no queue).",
        "The diff changed; remove the approval label and add it again at the current head.",
        "Run `gh -R o/r pr ready 5`.",
    ],
)
def test_an_instruction_to_merge_ready_or_approve_is_caught(text: str) -> None:
    assert offending_clauses(text)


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
        "Merging is not yours: `gh pr merge` is the operator's.",
        "Never run a command that would\nmerge the PR by hand.",
        "The PR is merged by hand by the operator.",
    ],
)
def test_a_prohibition_an_operator_sentence_or_an_fr_command_is_allowed(text: str) -> None:
    assert offending_clauses(text) == []


# ------------------------------------------------------------------ the shipped prose


def test_the_globs_reach_the_shipped_prose() -> None:
    names = {p.relative_to(ROOT).as_posix() for p in _shipped()}
    assert any(n.endswith(".yaml") and "/workflows/" in n for n in names)
    assert "plugins/super-fr/skills/fr-triage/SKILL.md" in names
    assert ".opencode/skills/fr-triage/SKILL.md" in names
    assert ".hermes/skills/fr/fr-triage/SKILL.md" in names


def test_no_shipped_skill_agent_or_rule_asks_for_the_label() -> None:
    found = {
        p.relative_to(ROOT).as_posix(): bad
        for p in _shipped()
        if (bad := offending_clauses(p.read_text(encoding="utf-8")))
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


_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`')


def _quoted_literals(path: Path) -> list[str]:
    """The quoted strings of a TypeScript file or a shell script, comment lines left out."""
    code = "\n".join(
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith(("//", "*", "/*") if path.suffix == ".ts" else "#")
    )
    return [m.group(0)[1:-1] for m in _STRING.finditer(code)]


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
    assert "plugins/super-fr/hooks/hermes/fr-isolation-guard.sh" in names
    assert {path for path, _ in _OPERATOR_PAGE} <= names
    for path, literal in _OPERATOR_PAGE:  # each exemption names a live literal and is needed
        assert literal in _python_literals(ROOT / path), (path, literal)
        assert offending_clauses(literal), (path, literal)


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
    assert bool(not _NO_PROSE.match(literal) and offending_clauses(literal)) is caught


def test_no_message_in_frs_source_asks_for_it() -> None:
    found: dict[str, list[str]] = {}
    for path in _sources():
        rel = path.relative_to(ROOT).as_posix()
        literals = _python_literals(path) if path.suffix == ".py" else _quoted_literals(path)
        bad = [
            s
            for lit in literals
            if not _NO_PROSE.match(lit) and (rel, lit) not in _OPERATOR_PAGE
            for s in offending_clauses(lit)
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
    from fr.triage.drift import resume_brief
    from fr.triage.queue_handback import carry_brief

    batch, judgements, facts = _inputs()
    return {
        "render_brief": render_brief(
            batch, judgements, facts, repo="o/widgets", closing_refs=[], reserved_version=None
        ),
        "conflict_brief": conflict_brief(
            batch,
            tests=None,
            pr=1,
            head="h",
            paths=["a"],
            branch="b",
            base="origin/main",
            mirrors=[],
        ),
        "carry_brief": carry_brief(
            batch,
            tests=None,
            pr=1,
            head="h",
            reset="r",
            carried=["c"],
            onto="main",
            onto_ref="fr-queue/main/1",
            branch="b",
        ),  # fmt: skip
        "resume_brief": resume_brief("r1", "b", "12.0.0"),
        "red_brief": red_brief(batch, tests=None, pr_url="u", head="h", checks=["ci"]),
        "archive_conflict_brief": archive_conflict_brief(
            batch, pr=2, head="h", branch="archive/x", base="origin/main"
        ),
        "adopt_message": adopt_message(batch, "item", "old", "new", None, None),
    }


def test_every_brief_renderer_carries_the_line() -> None:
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
    found = {name: bad for name, text in briefs.items() if (bad := offending_clauses(text))}
    assert found == {}, f"a brief asks for a merge, a ready or an approval: {found}"
