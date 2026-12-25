"""The `consumer-pipeline` 1 -> 2 migration (spec 2026-12-02-consumer-ci-pin R4, R7).

A consumer's acceptance pipeline scaffolded before the pin installs fr from `@main`, and
one scaffolded before #1408 checks out shallow. This hop edits the file as text and
changes only what the kind's version reads (`fr.artifacts.pipeline_text`):

- each unpinned super-fr install line gets the running fr's pinned URL and `  # <tag>` in
  place of its URL and its comment (`fr.artifacts.pipeline_text.install_parts`), keeping
  every other byte: its indentation, key or list marker, flags and the command after the
  URL; a line already pinned stays as it is;
- each GitHub or Gitea `actions/checkout` step gets `fetch-depth: 0` (inside its
  `with:`, which is added when absent), and each GitLab job holding an install line
  gets `GIT_DEPTH: "0"` in its own `variables:` (added after `stage:`/`image:`).

The pin is resolved once, and only when a line is unpinned. Every refusal fires before a
byte moves: a tag that cannot be read, or an edit the line model cannot place (a `with:`
or `variables:` in flow style), leaves the file byte-identical and fails the hop, which
holds the CLI-entry gate like any failed migration. The new text is written once.
"""

from __future__ import annotations

import re
from pathlib import Path

from fr.acceptance.pin import FrPin
from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.pipeline_text import (
    DEPTH_COMMENT,
    CheckoutStep,
    GitlabJob,
    PipelineFacts,
    facts_of_file,
    install_parts,
)
from fr.artifacts.registry import read_verbatim, split_lines
from fr.artifacts.runner import MIGRATIONS, SchemaMigration

KIND = "consumer-pipeline"

_DEPTH_VALUE = re.compile(
    r"^(?P<lead>\s*(?:fetch-depth|GIT_DEPTH):\s*)(?P<value>['\"]?[^\s#'\"]*['\"]?)"
)


def _ways_out(rel: str, what: str) -> str:
    return (
        f"{rel}: cannot place the edit in {what}: edit the step into block form, as "
        "`fr acceptance init` writes it, or run `fr acceptance init --refresh-ci` to "
        "rewrite the pipeline (spec 2026-12-02-consumer-ci-pin R4)"
    )


def _set_value(line: str, value: str, rel: str, what: str) -> str:
    """`line` with its depth value replaced by `value`. A value that is not one plain
    scalar (an expression such as `${{ inputs.depth }}`) refuses: replacing only its first
    token would leave the rest of it behind (review p1-r4)."""
    m = _DEPTH_VALUE.match(line)
    assert m is not None
    rest = line[m.end("value") :]
    if rest.strip() and not rest.lstrip().startswith("#"):
        raise ValueError(_ways_out(rel, f"{what} (a depth value that is not a plain number)"))
    return line[: m.end("lead")] + value + rest


def _checkout_edit(step: CheckoutStep, rel: str, lines: list[str]) -> dict[int, list[str]]:
    """`{line index: lines inserted after it}`, editing `lines` in place for a value."""
    if step.full:
        return {}
    if step.with_flow:
        raise ValueError(_ways_out(rel, f"{step.name()} (`with:` in flow style)"))
    if step.depth_index is not None:
        lines[step.depth_index] = _set_value(lines[step.depth_index], "0", rel, step.name())
        return {}
    pad = " " * step.key_indent
    if step.with_index is not None:
        child = next(
            (
                len(line) - len(line.lstrip(" "))
                for line in lines[step.with_index + 1 : step.end]
                if line.strip() and not line.strip().startswith("#")
            ),
            step.key_indent + 2,
        )
        return {step.with_index: [" " * child + "fetch-depth: 0" + DEPTH_COMMENT]}
    return {step.index: [pad + "with:", pad + "  fetch-depth: 0" + DEPTH_COMMENT]}


def _gitlab_edit(
    facts: PipelineFacts, job: GitlabJob, rel: str, lines: list[str]
) -> dict[int, list[str]]:
    if not job.holds_install or facts.job_full(job):
        return {}
    if job.variables_flow:
        raise ValueError(_ways_out(rel, f"job {job.name} (`variables:` in flow style)"))
    if job.merged_variables:
        raise ValueError(
            _ways_out(
                rel,
                f"job {job.name} (its `variables:` comes whole through a merge key, which a "
                "`variables:` of its own would replace)",
            )
        )
    if job.depth_index is not None:
        lines[job.depth_index] = _set_value(lines[job.depth_index], '"0"', rel, f"job {job.name}")
        return {}
    body = [
        k
        for k in range(job.index + 1, job.end)
        if lines[k].strip() and not lines[k].strip().startswith("#")
    ]
    child = _indent(lines[body[0]]) if body else 2
    if job.variables_index is not None:
        # The block's own child indent, not a fixed step (review p1-r2).
        own = next(
            (_indent(lines[k]) for k in body if k > job.variables_index),
            child + 2,
        )
        own = own if own > child else child + 2
        return {job.variables_index: [" " * own + 'GIT_DEPTH: "0"' + DEPTH_COMMENT]}
    # After the leading run of `stage:`/`image:` keys, each with its nested block: a
    # multi-line `image:` mapping is never split (review p1-r1).
    after = job.index
    kept = False
    for k in body:
        if _indent(lines[k]) > child:
            if not kept:
                break
            after = k
            continue
        kept = lines[k].strip().startswith(("stage:", "image:"))
        if not kept:
            break
        after = k
    depth = " " * (child + 2) + 'GIT_DEPTH: "0"' + DEPTH_COMMENT
    return {after: [" " * child + "variables:", depth]}


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def migrated_text(path: Path, text: str, rel: str) -> str | None:
    """The version-2 text of the pipeline `text` read at `path`, or None when nothing
    needs to change. Raises `ValueError` or `FrPinError`, writing nothing."""
    facts = facts_of_file(path, text)
    if facts is None or not facts.owned:
        raise ValueError(f"{rel}: not a consumer pipeline fr scaffolded")
    raw = split_lines(text)
    endings = [line[len(line.rstrip("\r\n")) :] for line in raw]
    lines = [line.rstrip("\r\n") for line in raw]
    newline = next((e for e in endings if e), "\n")
    inserts: dict[int, list[str]] = {}
    if facts.ci_type == "gitlab-ci":
        for job in facts.jobs:
            inserts.update(_gitlab_edit(facts, job, rel, lines))
    else:
        for step in facts.checkouts:
            inserts.update(_checkout_edit(step, rel, lines))
    if facts.unpinned:
        pin = _resolve_pin()
        for inst in facts.installs:
            if inst.pinned:
                continue
            parts = install_parts(lines[inst.index])
            if parts is None:
                raise ValueError(
                    _ways_out(
                        rel,
                        f"the fr install at line {inst.index + 1} (not a one-line "
                        '`uv tool install … "git+…"` command with nothing but a comment after '
                        "a `#`)",
                    )
                )
            lines[inst.index] = f"{parts.before}{pin.url()}{parts.rest.rstrip()}  # {pin.tag}"
    out: list[str] = []
    for i, line in enumerate(lines):
        out.append(line + endings[i])
        for extra in inserts.get(i, []):
            if not endings[i]:  # the last line had no newline: give it one first
                out[-1] = line + newline
                endings[i] = newline
            out.append(extra + newline)
    new = "".join(out)
    return None if new == text else new


def _resolve_pin() -> FrPin:
    """The running fr's pin, read through the module so a test that replaces
    `fr.acceptance.pin.default_ls_remote` never meets the network (R7)."""
    import fr
    from fr.acceptance import pin

    return pin.resolve_fr_pin(fr.__version__, ls_remote=pin.default_ls_remote)


def _default_branchs(path: Path, text: str, rel: str) -> str | None:
    """The default branch's pipeline, when it is migrated already and this branch has only the
    *text* it was cut with. Migrating that text here would pin another release and make a
    conflict with the default branch that the branch did not have (gh#2198)."""
    from fr.config.migrate import _default_commit, merge_base
    from fr.settings import SettingsError
    from fr.settings.load import show_at_commit

    root = path.parents[len(Path(rel).parts) - 1]
    try:
        found = _default_commit(root)
        base = None if found is None else merge_base(root, found[1])
        if found is None or base is None or show_at_commit(root, base, rel) != text:
            return None
        theirs = show_at_commit(root, found[1], rel)
        facts = None if theirs is None else facts_of_file(path, theirs)
        if facts is None or not facts.owned or facts.unpinned:
            return None
        return theirs if theirs is not None and migrated_text(path, theirs, rel) is None else None
    except SettingsError, OSError, ValueError:
        return None


def migrate_1_to_2(path: Path) -> None:
    from fr.acceptance.ci import SCAFFOLD_PATHS
    from fr.artifacts.pipeline_text import ci_type_of

    bom, text = read_verbatim(path)
    ci_type = ci_type_of(path)
    rel = SCAFFOLD_PATHS[ci_type] if ci_type is not None else str(path)
    new = _default_branchs(path, bom + text, rel) if ci_type is not None else None
    if new is None and (mine := migrated_text(path, text, rel)) is not None:
        new = bom + mine
    if new is not None:
        write_text_atomic(path, new)


MIGRATIONS.register(
    SchemaMigration(
        kind=KIND,
        from_version=1,
        to_version=2,
        fn=migrate_1_to_2,
        description="consumer-pipeline 1 -> 2: pin the fr install, full history",
    )
)
