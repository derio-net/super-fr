"""`fr ops stub` (spec 2026-11-01-ops-gate-probes R11, §D): one op stub per devops
command step, and the `(op: step-<n>)` pointer that points the step at it; and one op
`walk-<row-id>` per acceptance row a person walks before the merge that no op names (spec
2026-12-batch-premerge-ops-coverage R9), carrying the walk's commands.

`propose` and `propose_walks` are pure. The stub's `check:` is the `TODO` sentinel
(`fr.ops.model.TODO_CHECK`): `fr ops status` reports it UNVERIFIABLE and `fr plan
self-review` refuses it, so a stub that nobody finished cannot pass for a probe.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable, Collection, Sequence, Set
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fr.gates import READ_TAG_ALTERNATION, read_old_gate
from fr.ops.gap import command_steps, step_apply_parts
from fr.ops.model import TODO_CHECK
from fr.spec import _step, test_plan_steps

if TYPE_CHECKING:
    from fr.ops.coverage import OwedRow
    from fr.verification.model import StrategyManifest

SUMMARY_MAX = 80
"""The longest `summary:` a stub carries; a longer step text is clipped with `…`."""

_LEAD_RE = re.compile(
    r"^(?P<lead>\s*(?:\d+[.)]|[-*])\s+"
    rf"(?:\[(?P<tag>{READ_TAG_ALTERNATION})\](?:\s+|$))?)(?P<rest>.*)$"
)
_ITEM_PREFIX = re.compile(r"^\s*(?:\d+[.)]|[-*])\s+")


class StubError(ValueError):
    """`fr ops stub` refuses; nothing was written."""


@dataclass(frozen=True)
class SpecEdit:
    """One step's pointer: the line as written, and the line with `(op: <id>) ` in."""

    n: int
    op_id: str
    old: str
    new: str
    line: int
    """The 0-based line index of the step's first line in the spec text."""


def _clip(text: str) -> str:
    return text if len(text) <= SUMMARY_MAX else text[: SUMMARY_MAX - 1].rstrip() + "…"


def propose(
    spec_text: str,
    existing_ops: Collection[str],
    exit_gates: Set[str],
    *,
    source: object = None,
) -> tuple[list[dict[str, object]], list[SpecEdit]]:
    """`(new ops as ops.yaml mappings, spec edits)` for the devops command steps of
    `spec_text` that have no pointer. `StubError` for an id already declared."""
    ops: list[dict[str, object]] = []
    edits: list[SpecEdit] = []
    steps = {s.n: s for s in test_plan_steps(spec_text, source=source)}
    for cs in command_steps(list(steps.values()), exit_gates):
        op_id = f"step-{cs.n}"
        if op_id in existing_ops:
            raise StubError(f"op {op_id!r} is already declared; nothing was written")
        step = steps[cs.n]
        first = step.raw[0] if step.raw else ""
        m = _LEAD_RE.match(first)
        commands, prose = step_apply_parts(step)
        if m is None or step.line is None or not commands:
            continue
        summary = _step(cs.n, _ITEM_PREFIX.sub("", " ".join(prose.split()), count=1)).text
        ops.append(
            {
                "id": op_id,
                "summary": _clip(summary or f"step {cs.n} commands"),
                "phase": "post-merge",
                "apply": " && ".join(commands),
                "mutating": True,
                "check": TODO_CHECK,
            }
        )
        lead, rest = m["lead"], m["rest"]
        if m["tag"]:  # R29b: a line the stub rewrites carries the new name
            lead = lead.replace(f"[{m['tag']}]", f"[{read_old_gate(m['tag'])}]", 1)
        new = f"{lead.rstrip()} (op: {op_id})" + (f" {rest}" if rest else "")
        edits.append(SpecEdit(cs.n, op_id, first, new, step.line))
    return ops, edits


_NOT_IN_OP_ID = re.compile(r"[^\w.-]+")
_PLACEHOLDER = re.compile(r"(\{\w+\})")
TO_FILL = ("<run-id>", "<branch>")
"""What the caller passes for a run or a branch it cannot tell: left for a person to fill."""


def _word(value: str) -> str:
    return value if value in TO_FILL else shlex.quote(value)


def walk_commands(
    manifest: StrategyManifest, row_id: str, scenario: str | None, run: str, branch: str
) -> list[str]:
    """What an operator runs, from the repo root, to walk one row on *manifest*'s strategy.
    `fr verification walk` for most; for a `source: prerelease` strategy, which `walk` refuses,
    the route: cut the rc (`fr verification prerelease` prints its `<source>`), then ONE shell
    line that installs it into a throwaway prefix through the repo's install contract
    (`UV_TOOL_*` inside the prefix, as the walk does, so the operator's own `fr` is untouched)
    and runs the scenario in the client repo with the prefix first on PATH. It runs as written
    once `<source>` and `<client-repo>` are filled."""
    if manifest.source != "prerelease":
        return [
            f"fr verification walk --run {_word(run)} --model <model> --strategy "
            f"{shlex.quote(manifest.verification)} --client <client-repo> --row "
            f"{shlex.quote(row_id)}"
        ]
    values = {
        "prefix": ('"$prefix"',),
        "bin": ('"$prefix/bin"',),
        "source": ("<source>",),
        "repo": ('"$repo"',),
        "worktree": ('"$repo"',),
        "client": ("<client-repo>",),
        "fixture": ("<client-repo>",),
        "scenario": ('"$repo"/', shlex.quote(scenario) if scenario else "<scenario>"),
    }

    def shell(argv: Sequence[str]) -> str:
        """*argv* as one shell line: each `{name}` its value, everything else quoted."""
        return " ".join(
            "".join(
                "".join(values[part[1:-1]])
                if part[1:-1] in values and part[:1] == "{"
                else shlex.quote(part)
                for part in _PLACEHOLDER.split(arg)
                if part
            )
            or "''"
            for arg in argv
        )

    install = shell(manifest.install or ())
    walk = shell(("sh", *(manifest.scenario or ("{scenario}",))))
    return [
        f"fr verification prerelease --branch {_word(branch)}",
        f'repo=$(pwd) prefix=$(mktemp -d) && UV_TOOL_DIR="$prefix/uv-tools" '
        f'UV_TOOL_BIN_DIR="$prefix/bin" {install} && cd <client-repo> && '
        f'PATH="$prefix/bin:$PATH" {walk}',
    ]


def walk_op_id(row_id: str) -> str:
    """The id of the op that walks *row_id*: `walk-<row-id>`, anything an op id cannot hold
    made a `-`."""
    return "walk-" + (_NOT_IN_OP_ID.sub("-", row_id).strip("-") or "row")


def propose_walks(
    rows: Sequence[OwedRow],
    existing_ops: Collection[str],
    commands: Callable[[OwedRow], list[str]],
) -> list[dict[str, object]]:
    """One op stub per row in *rows* (the rows no op names), as `ops.yaml` mappings:
    `walk-<row-id>`, pre-merge, `rows: [<row-id>]`, the walk's *commands* and `check: TODO`.
    A row whose `walk-<row-id>` is already declared is left alone."""
    out: list[dict[str, object]] = []
    for row in rows:
        op_id = walk_op_id(row.id)
        if op_id in existing_ops:
            continue
        out.append(
            {
                "id": op_id,
                "summary": f"Walk the acceptance row {row.id} ({row.strategy}) before the merge",
                "phase": "pre-merge",
                "rows": [row.id],
                "commands": commands(row),
                "check": TODO_CHECK,
            }
        )
    return out


def apply_edits(spec_text: str, edits: list[SpecEdit]) -> str:
    """`spec_text` with each edit's line replaced, by the line index the parser recorded
    (so an identical line earlier in the spec is never the one changed). A line whose
    content is no longer the edit's `old` is a `StubError`; line endings are kept."""
    lines = spec_text.splitlines(keepends=True)
    for edit in edits:
        if not 0 <= edit.line < len(lines):
            raise StubError(f"step {edit.n}: its line moved; nothing was written")
        content = lines[edit.line].splitlines()[0] if lines[edit.line].strip("\r\n") else ""
        if content != edit.old:
            raise StubError(f"step {edit.n}: its line moved; nothing was written")
        lines[edit.line] = edit.new + lines[edit.line][len(content) :]
    return "".join(lines)


def _block(items: list[dict[str, object]], indent: str, eol: str) -> str:
    import yaml

    dumped = yaml.safe_dump(
        items, sort_keys=False, default_flow_style=False, allow_unicode=True, width=10**6
    )
    return "".join(f"{indent}{ln}{eol}" for ln in dumped.splitlines())


_OPS_KEY = re.compile(r"^ops:(?P<tail>.*)$")
_SCHEMA_KEY = re.compile(r"^schema_version:.*$")


def append_ops(existing: str | None, new_ops: list[dict[str, object]]) -> str:
    """`ops.yaml`'s text with `new_ops` appended as text (review p3-r3): every existing
    byte, comment and layout kept; stamped at the ops kind's current version, never
    below the stamp it already carries; created when `existing` is `None`. `StubError`
    for an `ops:` written in flow style with members."""
    import yaml

    from fr.artifacts.registry import ARTIFACT_KINDS

    version = ARTIFACT_KINDS["ops"].current_version
    if not existing or not existing.strip():
        return f"schema_version: {version}\nops:\n" + _block(new_ops, "", "\n")
    eol = "\r\n" if "\r\n" in existing else "\n"
    lines = existing.splitlines(keepends=True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += eol
    before = yaml.safe_load(existing) or {}
    had = before.get("schema_version") if isinstance(before, dict) else None
    if isinstance(had, int) and not isinstance(had, bool) and had > version:
        version = had
    count = len(before.get("ops") or [])
    ops_at = next((i for i, ln in enumerate(lines) if _OPS_KEY.match(ln.rstrip("\r\n"))), None)
    if ops_at is None:
        lines += ["ops:" + eol, _block(new_ops, "", eol)]
    else:
        tail = _OPS_KEY.match(lines[ops_at].rstrip("\r\n"))["tail"]  # type: ignore[index]
        code = tail.split("#", 1)[0].strip()
        if code == "[]":
            lines[ops_at] = lines[ops_at].replace("[]", "", 1).rstrip(" \t\r\n") + eol
        elif code:
            raise StubError("ops.yaml writes `ops:` in flow style; use a block list first")
        indent: str | None = None
        last = ops_at
        for i in range(ops_at + 1, len(lines)):
            text = lines[i].rstrip("\r\n")
            if not text.strip() or text.lstrip().startswith("#"):
                continue
            if text[:1] not in (" ", "\t", "-"):
                break
            if indent is None and text.lstrip().startswith("- "):
                indent = text[: len(text) - len(text.lstrip())]
            last = i
        end = last + 1
        lines.insert(end, _block(new_ops, indent or "", eol))
    text = "".join(lines)
    stamp = next(
        (i for i, ln in enumerate(text.splitlines(keepends=True)) if _SCHEMA_KEY.match(ln)), None
    )
    if stamp is None:
        text = f"schema_version: {version}" + eol + text
    else:
        parts = text.splitlines(keepends=True)
        parts[stamp] = f"schema_version: {version}" + eol
        text = "".join(parts)
    after = yaml.safe_load(text)
    if not isinstance(after, dict) or len(after.get("ops") or []) != count + len(new_ops):
        raise StubError("could not append to ops.yaml without rewriting it; nothing was written")
    return text
