"""The `consumer-pipeline` 1 -> 2 migration (spec 2026-12-02-consumer-ci-pin R4, R7).

A consumer's acceptance pipeline scaffolded before the pin installs fr from `@main`, and
one scaffolded before #1408 checks out shallow. This hop edits the file as text and
changes only what the kind's version reads (`fr.artifacts.pipeline_text`):

- each unpinned super-fr install line gets the running fr's pinned URL and `  # <tag>` in
  place of its URL and its comment (`fr.artifacts.pipeline_text.install_parts`), keeping
  every other byte: its indentation, key or list marker, flags and the command after the
  URL; a line already pinned stays as it is;
- each GitHub or Gitea `actions/checkout` step gets `fetch-depth: 0` (inside its
  `with:`, which is added when absent), and each GitLab job that gets an install line
  gets `GIT_DEPTH: "0"` in its own `variables:` (added after `stage:`/`image:`), unless a
  template it merges has it by then.

The pin is resolved once, and only when a line is unpinned. Every refusal fires before a
byte moves: a tag that cannot be read, or an edit the line model cannot place (a `with:`
or `variables:` in flow style), leaves the file byte-identical and fails the hop, which
holds the CLI-entry gate like any failed migration.

The lines do not show all that YAML reads in them: a comment is text inside a multi-line
string, and a quoted key is the same key. So the new text is read as YAML beside the old one
before it is written (`_checked`), and an edit that changes anything else is refused too, and
so is one that takes a variable from a GitLab job.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from fr.acceptance.pin import FrPin
from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.pipeline_text import (
    DEPTH_COMMENT,
    SUPER_FR_LINE,
    CheckoutStep,
    GitlabJob,
    PipelineFacts,
    ci_type_of,
    facts_of_file,
    install_parts,
    split_header,
)
from fr.artifacts.registry import read_verbatim, split_lines
from fr.artifacts.runner import MIGRATIONS, SchemaMigration

if TYPE_CHECKING:
    import yaml

KIND = "consumer-pipeline"

_DEPTH_VALUE = re.compile(
    r"^(?P<lead>\s*(?:fetch-depth|GIT_DEPTH):\s*)(?P<value>['\"]?[^\s#'\"]*['\"]?)"
)


_BLOCK_FORM = "edit the step into block form, as `fr acceptance init` writes it"


def _ways_out(rel: str, what: str, by_hand: str = _BLOCK_FORM) -> str:
    does = (
        "prints the jobs to paste over the old ones"
        if ci_type_of(Path(rel)) == "gitlab-ci"
        else "rewrites the pipeline"
    )
    return (
        f"{rel}: cannot place the edit in {what}: {by_hand}, or, under the repo placement, run "
        f"`FR_SKIP_MIGRATION=1 fr acceptance init --refresh-ci`, which {does} "
        "(spec 2026-12-02-consumer-ci-pin R4)"
    )


def _said(error: Exception) -> str:
    return " ".join(str(error).split())[:200]


def _set_value(line: str, value: str, rel: str, what: str) -> str:
    """`line` with its depth value replaced by `value`. A value that is not one plain
    scalar (an expression such as `${{ inputs.depth }}`) refuses: replacing only its first
    token would leave the rest of it behind (review p1-r4)."""
    m = _DEPTH_VALUE.match(line)
    assert m is not None
    rest = line[m.end("value") :]
    if rest.strip() and not rest.lstrip().startswith("#"):
        raise ValueError(_ways_out(rel, f"{what} (a depth value that is not a plain number)"))
    if m["value"]:
        return line[: m.end("lead")] + value + rest
    key = m["lead"].rstrip()  # an empty value: the blanks after the key are a comment's
    return f"{key} {value}{m['lead'][len(key) :]}{rest}".rstrip()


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


def _gitlab_edit(job: GitlabJob, rel: str, lines: list[str]) -> dict[int, list[str]]:
    if job.variables_flow:
        raise ValueError(_ways_out(rel, f"job {job.name} (`variables:` in flow style)"))
    if job.merged_variables:
        raise ValueError(
            _ways_out(
                rel,
                f"job {job.name} (a merge key may bring its whole `variables:`, which a "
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
    if not body:
        raise ValueError(_ways_out(rel, f"job {job.name} (written on one line)"))
    child = _indent(lines[body[0]])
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
    deep, now = _deepened(path, text, rel, facts)
    pin = _resolve_pin() if facts.unpinned else None
    if pin is not None:
        lines, endings = _lines(deep)
        # The depth adds no install line, so the two readings hold the same ones in order; the
        # operator is told the line of the file as it is.
        for told, inst in zip(facts.installs, now.installs, strict=True):
            if inst.pinned:
                continue
            pinned = _pinned_line(lines[inst.index], pin)
            if pinned is None:
                raise ValueError(
                    _ways_out(
                        rel,
                        f"the fr install at line {told.index + 1} (not a one-line "
                        '`uv tool install … "git+…"` command with nothing but a comment after '
                        "a `#`)",
                    )
                )
            lines[inst.index] = pinned
        deep = _joined(lines, endings, {})
    if deep == text and now.version == 2:
        return None
    _checked(path, text, deep, rel, pin, facts)
    return deep


def _lines(text: str) -> tuple[list[str], list[str]]:
    """The lines of *text* and the ending of each."""
    raw = split_lines(text)
    lines = [line.rstrip("\r\n") for line in raw]
    return lines, [line[len(kept) :] for line, kept in zip(raw, lines)]


def _joined(lines: list[str], endings: list[str], inserts: dict[int, list[str]]) -> str:
    """The text of *lines*, with the new lines of *inserts* after the line of each index."""
    newline = next((e for e in endings if e), "\n")
    out: list[str] = []
    for i, (line, ending) in enumerate(zip(lines, endings)):
        added = inserts.get(i, [])
        # a last line that had no newline gets one before what is added after it
        out += [line, ending or (newline if added else "")]
        out += [extra + newline for extra in added]
    return "".join(out)


_ROUNDS: tuple[Callable[[GitlabJob], bool], ...] = (
    lambda job: job.holds_install and not job.merged_variables,
    lambda job: not job.merged_variables,
    lambda job: True,
)
"""Which of the shallow GitLab jobs each reading edits. The jobs with an install line of their
own come first, for one may be the template another merges; a job that takes its variables whole
from a template comes last, when that one has its depth."""


def _deepened(path: Path, text: str, rel: str, facts: PipelineFacts) -> tuple[str, PipelineFacts]:
    """*text* with full history for each checkout and job that lacks it, and its facts."""
    if facts.ci_type != "gitlab-ci":
        lines, endings = _lines(text)
        inserts: dict[int, list[str]] = {}
        for step in facts.checkouts:
            inserts.update(_checkout_edit(step, rel, lines))
        text = _joined(lines, endings, inserts)
        return text, _facts(path, text)
    for ready in _ROUNDS:
        jobs = [j for j in facts.jobs if j.gets_install and not facts.job_full(j) and ready(j)]
        if not jobs:
            continue
        lines, endings = _lines(text)
        inserts = {}
        for job in jobs:
            inserts.update(_gitlab_edit(job, rel, lines))
        text = _joined(lines, endings, inserts)
        facts = _facts(path, text)
    return text, facts


def _facts(path: Path, text: str) -> PipelineFacts:
    facts = facts_of_file(path, text)
    assert facts is not None  # `path` is a scaffold path: it had facts before
    return facts


def _pinned_line(line: str, pin: FrPin) -> str | None:
    parts = install_parts(line)
    if parts is None:
        return None
    return f"{parts.before}{pin.url()}{parts.rest.rstrip()}  # {pin.tag}"


def _checked(
    path: Path, text: str, new: str, rel: str, pin: FrPin | None, before: PipelineFacts
) -> None:
    """Refuse the edited text *new* unless it is YAML that says the same as *text* but for the
    edit, leaves each GitLab job its variables, and reads as version 2. The nodes are compared,
    not their values: a date no calendar has or an unknown tag hides nothing. A text that is no
    YAML is refused, for nothing can tell then what the edit did."""
    import yaml

    from fr.yamlio import compose_foreign

    (header, body), (new_header, new_body) = split_header(text), split_header(new)
    try:
        old = compose_foreign(body)
    except yaml.YAMLError as e:
        what = f"the pipeline (it is no YAML: {_said(e)})"
        raise ValueError(_ways_out(rel, what, "correct it")) from e
    try:
        now = compose_foreign(new_body)
    except yaml.YAMLError as e:
        raise ValueError(
            _ways_out(rel, f"the pipeline (the result would be no YAML: {_said(e)})")
        ) from e
    other = old if old is None or now is None else _other(old, now, pin)
    if header != new_header or other is not None:
        at = other.start_mark.line + 1 if other is not None else 1
        raise ValueError(
            _ways_out(
                rel,
                f"what starts at line {at} (the edit would change more than the pin and the "
                "depth: a comment inside a multi-line string, or a key written twice)",
            )
        )
    facts = _facts(path, new)
    if before.ci_type == "gitlab-ci" and before.shallow:
        _keeps_variables(before, facts, rel)
    if facts.version != 2:
        lack = [f"line {i.index + 1} without a pin" for i in facts.installs if not i.pinned]
        lack += [f"{name} without full history" for name in facts.shallow]
        twice = _written_twice(old, set(facts.shallow))
        if twice is not None:
            what = (
                f"the pipeline (it leaves {', '.join(lack)}: line {twice.start_mark.line + 1} "
                f"writes the key {twice.value} a second time, and YAML takes the last one)"
            )
            raise ValueError(_ways_out(rel, what, "write the key once"))
        raise ValueError(_ways_out(rel, f"the pipeline (the edit would leave {', '.join(lack)})"))


def _written_twice(root: yaml.Node | None, jobs: set[str]) -> yaml.ScalarNode | None:
    """The first key that the GitLab pipeline *root* writes a second time: the name of one of
    *jobs* (`job <name>`), or a key of such a job or of its `variables:`."""
    import yaml

    def keys(node: yaml.Node | None) -> list[tuple[yaml.ScalarNode, yaml.Node]]:
        pairs = node.value if isinstance(node, yaml.MappingNode) else []
        return [(key, value) for key, value in pairs if isinstance(key, yaml.ScalarNode)]

    held = [(key, value) for key, value in keys(root) if f"job {key.value}" in jobs]
    blocks = [keys(job) for _, job in held]
    inner = [keys(v) for block in blocks for key, v in block if key.value == "variables"]
    for pairs in (held, *blocks, *inner):
        seen: set[str] = set()
        for key, _ in pairs:
            # a mapping may hold any number of merge keys
            if key.value in seen and key.value != "<<":
                return key
            seen.add(key.value)
    return None


def _keeps_variables(before: PipelineFacts, after: PipelineFacts, rel: str) -> None:
    """Refuse an edit after which a job has not every variable but `GIT_DEPTH` as it was: a
    `variables:` added to one mapping hides the one that a job merges from another. GitLab adds
    the variables of the jobs a job `extends:` to its own one by one, and no edit touches
    `extends:`, so what each mapping holds itself decides for all of them."""
    was, now = before.variables, after.variables
    if was is None or now is None:
        what = f"the pipeline (its jobs cannot be read: {before.unread or after.unread})"
        raise ValueError(_ways_out(rel, what, "correct it"))
    for name in sorted(was.keys() | now.keys()):
        if was.get(name, {}) != now.get(name, {}):
            raise ValueError(
                _ways_out(rel, f"job {name} (it would lose a variable that a merge key brings)")
            )


_DEPTH_KEYS = {"fetch-depth": "with", "GIT_DEPTH": "variables"}
"""Each depth key -> the mapping it is a key of."""


def _other(old: yaml.Node, new: yaml.Node, pin: FrPin | None) -> yaml.Node | None:
    """The first node of *old* that *new* differs from by more than the edit, or None."""
    import yaml

    if type(old) is not type(new) or old.tag != new.tag:
        return old
    if isinstance(old, yaml.ScalarNode):
        return None if _same_text(old, new.value, pin) else old
    if isinstance(old, yaml.SequenceNode):
        if len(old.value) != len(new.value):
            return old
        found = (_other(a, b, pin) for a, b in zip(old.value, new.value))
        return next((node for node in found if node is not None), None)
    left = list(reversed(old.value))
    for key, value in new.value:
        if left and _other(left[-1][0], key, pin) is None:
            before = left.pop()[1]
            empty = isinstance(before, yaml.ScalarNode) and not before.value
            if _is_depth(key, value) and isinstance(before, yaml.ScalarNode):
                continue
            if empty and _holds_depth_alone(key, value):
                continue
            if (node := _other(before, value, pin)) is not None:
                return node
        elif not (
            (_is_depth(key, value) and not _has(old, key.value, merged=False))
            or (_holds_depth_alone(key, value) and not _has(old, key.value, merged=True))
        ):
            return old
    return old if left else None


def _same_text(old: yaml.ScalarNode, new: str, pin: FrPin | None) -> bool:
    """Whether *new* is the string *old*, or that with its fr install pinned. Only in a block is
    the comment part of the string. It must then end a line of it, which in a folded block may
    be several of the file's: a command folded after the comment would be lost in it."""
    if old.value == new:
        return True
    if pin is None:
        return False
    if old.style not in ("|", ">"):
        return SUPER_FR_LINE.sub(pin.url(), old.value) == new
    was, now = old.value.split("\n"), new.split("\n")
    return len(was) == len(now) and all(
        a == b or b == _pinned_line(a, pin) for a, b in zip(was, now)
    )


def _is_depth(key: yaml.Node, value: yaml.Node) -> bool:
    import yaml

    return isinstance(key, yaml.ScalarNode) and key.value in _DEPTH_KEYS and value.value == "0"


def _holds_depth_alone(key: yaml.Node, value: yaml.Node) -> bool:
    import yaml

    if not isinstance(value, yaml.MappingNode) or len(value.value) != 1:
        return False
    ((inner, depth),) = value.value
    return _is_depth(inner, depth) and _DEPTH_KEYS[inner.value] == key.value


def _has(mapping: yaml.Node, name: str, *, merged: bool) -> bool:
    """Whether *mapping* has the key *name*, with *merged* also one that a merge key brings."""
    import yaml

    for key, value in mapping.value:
        if key.value == name:
            return True
        if merged and key.value == "<<":
            brought = value.value if isinstance(value, yaml.SequenceNode) else [value]
            if any(isinstance(m, yaml.MappingNode) and _has(m, name, merged=True) for m in brought):
                return True
    return False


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
