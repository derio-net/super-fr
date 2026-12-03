"""A text model of a consumer's acceptance pipeline (spec 2026-12-02-consumer-ci-pin R2-R4).

`fr acceptance init` scaffolds the pipeline at one of `fr.acceptance.ci.SCAFFOLD_PATHS`.
This module reads one as lines, never through a YAML parser: the `consumer-pipeline`
kind's owner and stamp reader (`fr.artifacts.registry`), its 1 -> 2 migration
(`fr.artifacts.consumer_pipeline`), its validator and `fr acceptance check` all read the
same facts, and the migration edits the same lines it read, leaving every other byte.

It is import-light on purpose (no runner, no git): the registry imports it.

- **GitHub and Gitea.** A file is the kind's when it has the `name: acceptance-report`
  header and a super-fr install line. A checkout step is a list item whose own mapping
  holds `uses: …actions/checkout@…`; its block is the lines indented deeper than its
  `-`. It has full history when that block sets `fetch-depth: 0`.
- **GitLab.** A file is the kind's when it has a top-level `acceptance-report:` job and
  a super-fr install line. A job is a column-0 key; its block is the lines up to the next
  column-0 key. A job holding an install line has full history when its own
  `variables:` sets `GIT_DEPTH: "0"`, or, when it sets none, the top-level `variables:`
  does.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from fr.acceptance.ci import SCAFFOLD_PATHS
from fr.acceptance.pin import PIN_RE

SUPER_FR_LINE = re.compile(
    r"git\+https://github\.com/derio-net/super-fr(?:\.git)?@[^#\s\"]+#subdirectory=packages/fr"
)
"""A super-fr git install, pinned or not, with or without `.git` (R2)."""

UNPINNED_INSTALL = re.compile(
    r"uv tool install \"git\+https://github\.com/derio-net/super-fr(?:\.git)?@[^#\s\"]+"
    r"#subdirectory=packages/fr\"(?:\s+#.*)?$"
)
"""The span of a super-fr install line the migration replaces with the pinned line: the
`uv tool install` command and any trailing comment, never the key or list marker before it."""

DEPTH_COMMENT = " # check judges merged rows against the default branch's history"
"""The comment the scaffold writes beside `fetch-depth: 0` and `GIT_DEPTH: "0"`."""

_HEADER = re.compile(r"^name:\s*acceptance-report\s*(?:#.*)?$")
_GITLAB_JOB = re.compile(r"^acceptance-report:\s*(?:#.*)?$")
_TOP_KEY = re.compile(r"^(?P<key>[^\s#'\"][^:]*|\"[^\"]+\"|'[^']+'):(?:\s|$)")
_LIST_ITEM = re.compile(r"^(?P<indent>\s*)-(?:\s+|$)")
_CHECKOUT_USES = re.compile(r"(?:^|\s)uses:\s*['\"]?\S*actions/checkout@")
_FETCH_DEPTH = re.compile(
    r"^(?P<lead>\s*fetch-depth:\s*)(?P<value>['\"]?[^\s#'\"]*['\"]?)(?P<rest>.*)$"
)
_GIT_DEPTH = re.compile(
    r"^(?P<lead>\s*GIT_DEPTH:\s*)(?P<value>['\"]?[^\s#'\"]*['\"]?)(?P<rest>.*)$"
)
_WITH = re.compile(r"^(?P<indent>\s*)(?:-\s+)?with:\s*(?P<rest>.*)$")
_VARIABLES = re.compile(r"^(?P<indent>\s*)variables:\s*(?P<rest>.*)$")


def _zero(value: str | None) -> bool:
    return value is not None and value.strip("'\"") == "0"


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _blank_or_comment(line: str) -> bool:
    s = line.strip()
    return not s or s.startswith("#")


def ci_type_of(path: Path) -> str | None:
    """Which CI type's scaffold path `path` is, or None for any other file."""
    posix = Path(path).as_posix()
    for ci_type, rel in SCAFFOLD_PATHS.items():
        if posix == rel or posix.endswith("/" + rel):
            return ci_type
    return None


@dataclass(frozen=True)
class InstallLine:
    index: int
    """0-based line index."""
    pinned: bool


@dataclass(frozen=True)
class CheckoutStep:
    """One `actions/checkout` step of a GitHub or Gitea workflow."""

    index: int
    """The line holding `uses: …actions/checkout@…`."""
    key_indent: int
    """The column of the step's own keys (`uses:`, `with:`)."""
    end: int
    """One past the step's last line."""
    with_index: int | None
    with_flow: bool
    """`with:` is written in flow style (`with: {fetch-depth: 1}`): not editable as lines."""
    depth_index: int | None
    depth: str | None

    @property
    def full(self) -> bool:
        return _zero(self.depth)

    def name(self) -> str:
        return f"actions/checkout at line {self.index + 1}"


@dataclass(frozen=True)
class GitlabJob:
    name: str
    index: int
    end: int
    holds_install: bool
    variables_index: int | None
    variables_flow: bool
    depth_index: int | None
    depth: str | None


@dataclass(frozen=True)
class PipelineFacts:
    ci_type: str
    lines: tuple[str, ...]
    """The file's lines, line endings stripped."""
    owned: bool
    installs: tuple[InstallLine, ...]
    checkouts: tuple[CheckoutStep, ...]
    jobs: tuple[GitlabJob, ...]
    top_depth: str | None
    """`GIT_DEPTH` of GitLab's top-level `variables:`, or None."""

    def job_full(self, job: GitlabJob) -> bool:
        return _zero(job.depth) if job.depth is not None else _zero(self.top_depth)

    @property
    def shallow(self) -> tuple[str, ...]:
        """Human names of the checkout steps or jobs lacking full history (R3)."""
        if self.ci_type == "gitlab-ci":
            return tuple(
                f"job {j.name}" for j in self.jobs if j.holds_install and not self.job_full(j)
            )
        return tuple(step.name() for step in self.checkouts if not step.full)

    @property
    def unpinned(self) -> bool:
        return any(not line.pinned for line in self.installs)

    @property
    def version(self) -> int:
        return 1 if self.unpinned or self.shallow else 2


def consumer_pipeline_facts(text: str, ci_type: str) -> PipelineFacts:
    """The facts of a pipeline's `text` at `ci_type`'s scaffold path. Pure."""
    # A BOM before line 1 would hide the `name:` header (review p1-r3).
    lines = tuple(line.rstrip("\r") for line in text.removeprefix("\ufeff").split("\n"))
    installs = tuple(
        InstallLine(i, PIN_RE.search(line) is not None)
        for i, line in enumerate(lines)
        if not line.lstrip().startswith("#") and SUPER_FR_LINE.search(line)
    )
    if ci_type == "gitlab-ci":
        jobs, top_depth = _gitlab_jobs(lines, {i.index for i in installs})
        owned = bool(installs) and any(_GITLAB_JOB.match(line) for line in lines)
        return PipelineFacts(ci_type, lines, owned, installs, (), jobs, top_depth)
    owned = bool(installs) and any(_HEADER.match(line) for line in lines)
    return PipelineFacts(ci_type, lines, owned, installs, _checkouts(lines), (), None)


def facts_of_file(path: Path, text: str | None = None) -> PipelineFacts | None:
    """The facts of the file at `path` (or of `text`, read from it elsewhere), or None
    when `path` is not a scaffold path."""
    ci_type = ci_type_of(path)
    if ci_type is None:
        return None
    if text is None:
        text = Path(path).read_text(encoding="utf-8")
    return consumer_pipeline_facts(text, ci_type)


def _block_end(lines: tuple[str, ...], start: int, indent: int) -> int:
    """One past the last line after `start` indented deeper than `indent` (blank and
    comment lines inside the block count; trailing ones do not)."""
    end = start + 1
    last = start
    while end < len(lines):
        line = lines[end]
        if _blank_or_comment(line):
            end += 1
            continue
        if _indent(line) <= indent:
            break
        last = end
        end += 1
    return last + 1


def _checkouts(lines: tuple[str, ...]) -> tuple[CheckoutStep, ...]:
    steps: list[CheckoutStep] = []
    for i, line in enumerate(lines):
        m = _LIST_ITEM.match(line)
        if m is None or line.lstrip().startswith("#"):
            continue
        dash = len(m["indent"])
        end = _block_end(lines, i, dash)
        key_indent = len(m.group(0))
        uses_index = None
        for j in range(i, end):
            body = lines[j] if j > i else " " * key_indent + lines[j][key_indent:]
            if j > i and _indent(lines[j]) != key_indent:
                continue
            if _CHECKOUT_USES.search(body):
                uses_index = j
                break
        if uses_index is None:
            continue
        with_index = depth_index = None
        with_flow = False
        depth = None
        for j in range(i, end):
            if j > i and _indent(lines[j]) != key_indent:
                continue
            wm = _WITH.match(lines[j] if j > i else " " * key_indent + lines[j][key_indent:])
            if wm is None:
                continue
            with_index = j
            rest = wm["rest"].split("#", 1)[0].strip()
            if rest:
                with_flow = True
                fm = re.search(r"fetch-depth:\s*(['\"]?[^\s,}'\"]*['\"]?)", rest)
                depth = fm.group(1) if fm else None
            else:
                for k in range(j + 1, _block_end(lines, j, key_indent)):
                    dm = _FETCH_DEPTH.match(lines[k])
                    if dm is not None:
                        depth_index, depth = k, dm["value"]
                        break
            break
        steps.append(
            CheckoutStep(
                index=uses_index,
                key_indent=key_indent,
                end=end,
                with_index=with_index,
                with_flow=with_flow,
                depth_index=depth_index,
                depth=depth,
            )
        )
    return tuple(steps)


_Variables = tuple[int | None, bool, int | None, str | None]


def _variables(lines: tuple[str, ...], start: int, end: int, key_indent: int | None) -> _Variables:
    """`(variables_index, flow, depth_index, depth)` of the first `variables:` key at
    `key_indent` in `lines[start:end]`."""
    for j in range(start, end):
        if key_indent is not None and _indent(lines[j]) != key_indent:
            continue
        vm = _VARIABLES.match(lines[j])
        if vm is None:
            continue
        rest = vm["rest"].split("#", 1)[0].strip()
        if rest:
            fm = re.search(r"GIT_DEPTH:\s*(['\"]?[^\s,}'\"]*['\"]?)", rest)
            return j, True, None, fm.group(1) if fm else None
        for k in range(j + 1, _block_end(lines, j, _indent(lines[j]))):
            dm = _GIT_DEPTH.match(lines[k])
            if dm is not None:
                return j, False, k, dm["value"]
        return j, False, None, None
    return None, False, None, None


def _gitlab_jobs(
    lines: tuple[str, ...], install_indices: set[int]
) -> tuple[tuple[GitlabJob, ...], str | None]:
    tops = [
        (i, m["key"].strip("'\""))
        for i, line in enumerate(lines)
        if (m := _TOP_KEY.match(line)) is not None
    ]
    jobs: list[GitlabJob] = []
    top_depth: str | None = None
    for n, (i, name) in enumerate(tops):
        end = tops[n + 1][0] if n + 1 < len(tops) else len(lines)
        while end - 1 > i and _blank_or_comment(lines[end - 1]):
            end -= 1
        child = next(
            (_indent(lines[j]) for j in range(i + 1, end) if not _blank_or_comment(lines[j])),
            None,
        )
        if name == "variables":
            rest = lines[i].split(":", 1)[1].split("#", 1)[0].strip()
            if rest:
                fm = re.search(r"GIT_DEPTH:\s*(['\"]?[^\s,}'\"]*['\"]?)", rest)
                top_depth = fm.group(1) if fm else None
            else:
                for k in range(i + 1, end):
                    dm = _GIT_DEPTH.match(lines[k])
                    if dm is not None:
                        top_depth = dm["value"]
                        break
            continue
        var_index, flow, depth_index, depth = _variables(lines, i + 1, end, child)
        jobs.append(
            GitlabJob(
                name=name,
                index=i,
                end=end,
                holds_install=any(i < k < end for k in install_indices),
                variables_index=var_index,
                variables_flow=flow,
                depth_index=depth_index,
                depth=depth,
            )
        )
    return tuple(jobs), top_depth
