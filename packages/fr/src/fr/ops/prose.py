"""Post-merge operator steps written as prose (spec 2026-12-01-post-merge-steps R1-R4).

A step someone must run after a PR merges has one tracked carrier, the plan's `ops.yaml`
(`docs/ops.md`). This module finds the untracked ones: a command in a spec section whose
heading names a post-merge step (R1), and it holds the PR body's narrower word list (R4),
which `fr.record.pr_body.handwritten_after_merge` reads. Each list is defined here once.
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

SHELL_FENCE_TAGS: tuple[str, ...] = ("", "sh", "bash", "shell", "console", "zsh")
"""A fence with one of these info strings holds commands; any other language holds none."""

_HEADING_RE = re.compile(r"^(#{1,6})\s+(\S.*?)\s*#*\s*$")
_EXEMPT_RE = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?\s+)?(?:test plan|verification)\b", re.IGNORECASE)
"""`## Test Plan` and `## Verification` (a section number allowed): each has its own carrier."""


@dataclass(frozen=True)
class ProseStep:
    """A spec section that names a post-merge step and holds commands (R1)."""

    heading: str
    line: int
    commands: tuple[str, ...]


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
            cmds = tuple(commands + [s for s in spans if span_is_command(s)])
            if cmds:
                found.append(ProseStep(heading=open_[0], line=open_[1], commands=cmds))
        open_ = None
        commands.clear()
        prose.clear()

    for i, raw in enumerate(text.splitlines(), start=1):
        collecting = open_ is not None and exempt is None
        if FENCE_RE.match(raw):
            if fenced and collecting and fence_shell:
                commands.extend(fenced_commands(fence_lines))
            fenced, fence_shell = not fenced, _fence_tag(raw) in SHELL_FENCE_TAGS
            fence_lines = []
            continue
        if fenced:
            fence_lines.append(raw)
            continue
        heading = _HEADING_RE.match(raw.rstrip())
        if heading is None:
            if collecting:
                prose.append(raw)
            continue
        level, title = len(heading.group(1)), heading.group(2)
        if exempt is not None and level <= exempt:
            exempt = None
        if open_ is not None and level <= open_[2]:
            close()
        if level < 2 or exempt is not None:
            continue
        if _EXEMPT_RE.match(title):
            exempt = level
        elif open_ is None and names_step(title, SPEC_STEP_WORDS):
            open_ = (raw.rstrip(), i, level)
    close()
    return found


def prose_refusal(spec_rel: str, steps: Sequence[ProseStep]) -> str:
    """The refusal R2 names: the spec, each heading with its line, each command, and where a
    post-merge step belongs. There is no escape line."""
    lines = [f"{spec_rel}: a post-merge operator step is written as spec prose:"]
    for step in steps:
        lines.append(f"  line {step.line}: {step.heading}")
        lines.extend(f"    {cmd}" for cmd in step.commands)
    lines.append(
        "A step a human runs after merge belongs in the plan's ops.yaml (docs/ops.md; "
        "run and record it with fr ops); one that changes only the wave driver's own state "
        "belongs in the driver. Move it there, or take the command out of that section."
    )
    return "\n".join(lines)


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
    steps = post_merge_prose(text)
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
