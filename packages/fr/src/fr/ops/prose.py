"""Operator steps written as prose (spec 2026-12-01-post-merge-steps R1-R4, spec
2026-12-batch-premerge-ops-coverage R24).

A step someone must run after a PR merges has one tracked carrier, the plan's `ops.yaml`
(`docs/ops.md`), and so does a person's walk before the merge: an op that names its row. This
module finds the untracked ones: a command in a spec section whose heading names a post-merge
step (R1), or a person's work before the merge; and it holds the PR body's narrower word list
(R4), which `fr.record.pr_body.handwritten_after_merge` reads, and the scan of a hand-written
section before the merge, which `fr.record.pr_body.handwritten_before_merge` reads. Each list
and the section scan are defined here once.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from fr.ops.gap import _SPAN_RE, fenced_commands, span_is_command
from fr.spec import FENCE_RE

SPEC_STEP_WORDS: tuple[str, ...] = (
    "rollout",
    "roll-out",
    "after merge",
    "after-merge",
    "after merging",
    "after the merge",
    "once merged",
    "post-merge",
    "post merge",
    "deploy",
    "operator step",
)
"""R1: a spec heading containing one of these (case-insensitively) names a post-merge step."""

PR_BODY_STEP_WORDS: tuple[str, ...] = (
    "after merge",
    "after-merge",
    "after merging",
    "after the merge",
    "once merged",
    "post-merge",
    "post merge",
    "operator action",
    "rollout",
    "roll-out",
)
"""R4: the PR body's list, narrower than R1's (a `## Deployment notes` summary is allowed)."""

PRE_MERGE_STEP_WORDS: tuple[str, ...] = (
    "before merging",
    "before merge",
    "before the merge",
    "pre-merge",
    "pre merge",
    "operator walk",
    "manual step",
)
"""R24: a heading (or, in a PR body, a bold lead) containing one of these names a person's
work before the merge. Plain advice is normal text there, so such a section counts only when
it holds a command that is not an `fr ops` or `fr tester` call."""

_PROMPT = "$ "
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_LIST_OR_INDENT_RE = re.compile(r"^(?:\s*(?:[-*+]|\d+[.)])\s|\s{2,}\S)")


def _tracked(command: str) -> bool:
    """Whether *command* runs tracked work only: every part of its chain (`&&`, `||`, `;`,
    `|`, a newline, a substitution) an `fr ops` or `fr tester` call (p1-r7). A prompt sign
    before it is not part of it; text the scan cannot balance is not tracked."""
    from fr.ops.lint import simple_commands

    parts = simple_commands(command.strip().removeprefix(_PROMPT))
    if not parts:
        return False
    for argv in parts:
        words = argv[2:] if argv[:2] == ["uv", "run"] else argv
        if words[:1] != ["fr"] or words[1:2] not in (["ops"], ["tester"]):
            return False
    return True


SHELL_FENCE_TAGS: tuple[str, ...] = ("", "sh", "bash", "shell", "console", "zsh")
"""A fence with one of these info strings holds commands; any other language holds none."""

_HEADING_RE = re.compile(r"^(#{1,6})\s+(\S.*?)\s*#*\s*$")
_BOLD_RE = re.compile(r"^\s*\*\*([^*]+)\*\*")
_BOLD_LEVEL = 7
"""A bold lead opens a section deeper than any heading: the next heading or lead ends it."""
_EXEMPT_RE = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?\s+)?(?:test plan|verification)\b", re.IGNORECASE)
"""`## Test Plan` and `## Verification` (a section number allowed): each has its own carrier."""


@dataclass(frozen=True)
class ProseStep:
    """A spec section that names a post-merge step and holds commands (R1), or, with
    *before*, a person's work before the merge (R24)."""

    heading: str
    line: int
    commands: tuple[str, ...]
    before: bool = False


def names_step(text: str, words: Sequence[str]) -> bool:
    """Whether *text* contains one of *words*, case-insensitively."""
    folded = text.casefold()
    return any(w in folded for w in words)


def _fence_tag(line: str) -> str:
    """The first word of a fence line's info string, lowercased ('' when none)."""
    info = line.strip().lstrip("`~").strip()
    return info.split()[0].casefold() if info else ""


def post_merge_prose(text: str) -> list[ProseStep]:
    """Every section of a spec whose heading names a post-merge step and that holds a
    command (R1), in order. Only `##` and deeper headings open a section; a section runs to
    the next heading of the same or a higher level; the Test Plan and Verification sections
    and their subsections are never searched; headings inside a fence are not headings."""
    return _sections(text, SPEC_STEP_WORDS)


def pre_merge_prose(text: str) -> list[ProseStep]:
    """Every section of a spec whose heading names a person's work before the merge and that
    holds a command other than an `fr ops` or `fr tester` call (R24), read as
    `post_merge_prose` reads its sections."""
    return _sections(text, PRE_MERGE_STEP_WORDS, before=True)


def pr_body_pre_merge_prose(text: str, allowed: frozenset[str]) -> list[ProseStep]:
    """`pre_merge_prose` over the hand-written part of a PR body (R24): a `##` or deeper
    heading or a bold lead opens a section; a heading in *allowed* (fr's own) opens none."""
    return _sections(text, PRE_MERGE_STEP_WORDS, before=True, body=True, allowed=allowed)


def _sections(
    text: str,
    words: Sequence[str],
    *,
    before: bool = False,
    body: bool = False,
    allowed: frozenset[str] = frozenset(),
) -> list[ProseStep]:
    """The one section scan. *before*: only a command that is not an `fr ops`/`fr tester`
    call counts. *body*: a PR body, where a `##` or deeper heading and a bold lead open a
    section, an H1 and an HTML comment open none, and no section is exempt. A bold lead alone
    on its line is a heading; one with text after it ends at a later paragraph (p1-r18)."""
    found: list[ProseStep] = []
    open_: tuple[str, int, int] | None = None  # heading, line, level
    exempt: int | None = None  # level of the exempt section we are inside
    fenced, fence_shell = False, False
    fence_lines: list[str] = []
    commands: list[str] = []
    prose: list[str] = []

    def close() -> None:
        nonlocal open_
        if open_ is not None:
            spans = (" ".join(m.group(1).split()) for m in _SPAN_RE.finditer(" ".join(prose)))
            cmds = [*commands, *(s for s in spans if span_is_command(s))]
            if before:
                cmds = [c for c in cmds if not _tracked(c)]
            if cmds:
                found.append(ProseStep(open_[0], open_[1], tuple(cmds), before))
        open_ = None
        commands.clear()
        prose.clear()

    if body:  # a comment renders nothing, as in a PR template; its lines keep their count
        text = _COMMENT_RE.sub(lambda m: "\n" * m.group().count("\n"), text)
    after_blank = False  # a bold lead's section ends at a later paragraph (p1-r7)
    bold_alone = False  # unless the lead is alone on its line: then it is a heading (p1-r18)
    for i, raw in enumerate(text.splitlines(), start=1):
        collecting = open_ is not None and exempt is None
        if FENCE_RE.match(raw):
            if fenced and collecting and fence_shell:
                commands.extend(fenced_commands(fence_lines))
            fenced, fence_shell = not fenced, _fence_tag(raw) in SHELL_FENCE_TAGS
            fence_lines = []
            after_blank = False
            continue
        if fenced:
            fence_lines.append(raw)
            continue
        heading = _HEADING_RE.match(raw.rstrip())
        bold = _BOLD_RE.match(raw) if body and heading is None else None
        if heading is None and bold is None:
            if open_ is not None and open_[2] == _BOLD_LEVEL and raw.strip() and not bold_alone:
                if after_blank and not _LIST_OR_INDENT_RE.match(raw):
                    close()  # a paragraph that is not its list or fence
                    collecting = False
            after_blank = not raw.strip()
            if collecting:
                prose.append(raw)
            continue
        after_blank = False
        if heading is not None:
            level, title = len(heading.group(1)), heading.group(2)
        else:
            assert bold is not None
            level, title = _BOLD_LEVEL, bold.group(1)
        if exempt is not None and level <= exempt:
            exempt = None
        if open_ is not None and level <= open_[2]:
            close()
        if level < 2 or exempt is not None or raw.strip() in allowed:
            continue
        if not body and _EXEMPT_RE.match(title):
            exempt = level
        elif open_ is None and names_step(title, words):
            open_ = (raw.strip() if body else raw.rstrip(), i, level)
            bold_alone = bold is not None and not raw[bold.end() :].strip(" \t:.-—–")  # p1-r22
        if bold is not None and open_ is not None:
            prose.append(raw[bold.end() :])  # the rest of a lead line is text of its section
    close()
    return found


def prose_refusal(spec_rel: str, steps: Sequence[ProseStep]) -> str:
    """The refusal R2 and R24 name: the spec, each heading with its line, each command, and
    where the step belongs. There is no escape line."""
    lines: list[str] = []
    after = [s for s in steps if not s.before]
    if after:
        lines.append(f"{spec_rel}: a post-merge operator step is written as spec prose:")
        lines += _listed(after)
        lines.append(
            "A step a human runs after merge belongs in the plan's ops.yaml (docs/ops.md; "
            "run and record it with fr ops), an import into the wave driver's own state "
            "included. Move it there, or take the command out of that section."
        )
    before = [s for s in steps if s.before]
    if before:
        lines.append(f"{spec_rel}: a person's step before the merge is written as spec prose:")
        lines += _listed(before)
        lines.append(
            "A step a person runs before the merge belongs in an op of the plan's ops.yaml "
            "that names its acceptance row (`rows:`; `fr ops stub` proposes it), run with "
            "`fr ops gate --run <id> --gate ops-pre`. Move it there, or take the command out "
            "of that section."
        )
    return "\n".join(lines)


def _listed(steps: Sequence[ProseStep]) -> list[str]:
    lines: list[str] = []
    for step in steps:
        lines.append(f"  line {step.line}: {step.heading}")
        lines.extend(f"    {cmd}" for cmd in step.commands)
    return lines


def spec_prose_refusal(spec_rel: str, spec: Path) -> str | None:
    """`prose_refusal` for the spec at *spec*, or None when it holds no post-merge step. A
    spec file that is not there is None, its absence being another check's; one that is
    there and cannot be read as UTF-8 text is refused naming the read error. This is the
    refusal for it at every step: `fr.shape.spec_shape_problem` and
    `spec_test_plan_refusal` read it as None, so it is never taken for a missing section."""
    try:
        text = spec.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except UnicodeDecodeError as exc:
        return f"{spec_rel} cannot be read as UTF-8 text: {exc}"
    except OSError as exc:
        return f"{spec_rel} cannot be read: {exc.strerror or exc}"
    steps = post_merge_prose(text) + pre_merge_prose(text)
    return prose_refusal(spec_rel, steps) if steps else None


def spec_test_plan_refusal(repo_root: Path, spec_rel: str, spec: Path) -> str | None:
    """`fr.spec.test_plan_refusal` for the spec at *spec* (gh#2216), asked where
    `spec_prose_refusal` is. None for an unreadable spec, under `artifacts.test_plan: off`,
    where the close-out reads no Test Plan, and for a spec that already merged: its author is
    gone and it may be frozen, so it keeps `fr closeout outcome --na`."""
    from fr.settings import disabled
    from fr.spec import test_plan_refusal

    try:
        text = spec.read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return None
    if disabled(repo_root, "test_plan"):
        return None
    why = test_plan_refusal(text, spec_rel)
    return None if why is None or _merged_spec(repo_root, spec, text) else why


def _merged_spec(repo_root: Path, spec: Path, text: str) -> bool:
    """Whether the spec at *spec* merged as it reads now: its feature's merge is known under
    quiet and stealth, and the default branch holds this *text* under `repo`."""
    from fr.artifacts.layout import layout_for
    from fr.git import GitUnavailableError, git_answer
    from fr.placement.ledger import known_merged
    from fr.workflow.reachability import ORIGIN_HEAD

    home = layout_for(repo_root, read_only=True).home_of(spec)
    if home is not None:
        return known_merged(repo_root, home.feature)
    if not spec.resolve().is_relative_to(repo_root.resolve()):
        return False
    rel = spec.resolve().relative_to(repo_root.resolve()).as_posix()
    try:
        there = git_answer(repo_root, "show", f"{ORIGIN_HEAD}:{rel}")
    except GitUnavailableError:
        return False
    return there.returncode == 0 and there.stdout == text
