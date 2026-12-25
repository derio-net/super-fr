"""A text model of a consumer's acceptance pipeline (spec 2026-12-02-consumer-ci-pin R2-R4).

`fr acceptance init` scaffolds the pipeline at one of `fr.acceptance.ci.SCAFFOLD_PATHS`.
This module reads one as lines: the `consumer-pipeline` kind's owner and stamp reader
(`fr.artifacts.registry`), its 1 -> 2 migration (`fr.artifacts.consumer_pipeline`), its
validator and `fr acceptance check` all read the same facts, and the migration edits the
same lines it read, leaving every other byte. Only what a GitLab job gets from elsewhere is read
through a YAML parser as well, because anchors, merge keys, `extends:` and `default:` bring
its `GIT_DEPTH`, its other variables and its install.

It is import-light on purpose (no runner, no git): the registry imports it.

- **GitHub and Gitea.** A file is the kind's when it has the `name: acceptance-report`
  header and a super-fr install line. A checkout step is a list item whose own mapping
  holds `uses: …actions/checkout@…`; its block is the lines indented deeper than its
  `-`. It has full history when that block sets `fetch-depth: 0`.
- **GitLab.** A file is the kind's when it has a top-level `acceptance-report:` job and
  a super-fr install line. A job is a column-0 key that holds a mapping and is none of
  GitLab's own keywords; its block is the lines up to the next column-0 key. It gets an
  install when its block holds one, or when an alias, a merge key or a `!reference` brings
  one into its scripts that is no line of the `before_script:` all jobs share: the text
  cannot tell which of those run `fr`. `acceptance-report` does, so it counts for every
  install that it runs, the shared one and that of a job it `extends:` too.
  Such a job has full history when the `GIT_DEPTH` it gets is `0`: its own, one an anchor or
  a merge key brings, the nearest of the jobs it `extends:` (the last named first), else the
  top-level `variables:` unless its `inherit: variables:` keeps them out. A template that
  holds the install is judged itself, and not another job that only `extends:` it. A `spec:`
  header, which GitLab lets stand before the pipeline as a document of its own, is left out.
  A text that is not YAML is read by its lines alone, to tell its version: a job's own
  install, and its own `variables:`, else the top-level ones. The migration refuses it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from fr.acceptance.ci import SCAFFOLD_PATHS
from fr.acceptance.pin import PIN_RE

SUPER_FR_LINE = re.compile(
    r"git\+https://github\.com/derio-net/super-fr(?:\.git)?@(?P<ref>[^#\s\"]+)"
    r"#subdirectory=packages/fr"
)
"""A super-fr git install, pinned or not, with or without `.git` (R2)."""

_COMMIT = re.compile(r"[0-9a-f]{40}")
_INSTALL = "uv tool install"
_FLAGS = re.compile(r"""(?:[^"'#]|"[^"\\#]*"|'[^'#]*')*\s\"""")
"""What stands between `uv tool install` and the URL: flags, each quoted word closed, and the
URL's opening quote. The first character of each part tells which one it is, so a long line is
read once."""


@dataclass(frozen=True)
class InstallParts:
    """What the migration keeps of a super-fr install line, whose URL and comment it replaces.
    `before` ends in `uv tool install`, its flags and the URL's opening quote; `rest` runs
    from the closing quote to the comment, or to the end of the line."""

    before: str
    rest: str


def _comment_at(line: str) -> int | None:
    """Where the line's comment starts: the first `#` after a blank, or at the start, that is
    outside every quote, read from the start of the line. -1 when a quote is still open at
    its end, so where the line ends cannot be told."""
    quote = None
    i = 0
    while i < len(line):
        c = line[i]
        if quote == '"' and c == "\\":
            i += 2
            continue
        if quote is not None:
            quote = None if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t"):
            return i
        i += 1
    return -1 if quote is not None else None


def install_parts(line: str) -> InstallParts | None:
    """The parts of a super-fr install *line*, or None when the edit cannot be placed safely:
    a quote open at its end, a `#` after the URL that is no comment, or a line continued on
    the next one."""
    m = SUPER_FR_LINE.search(line)
    at = _comment_at(line)
    if m is None or at == -1 or line[m.end() : m.end() + 1] != '"':
        return None
    before = line[: m.start()]
    command = before.rfind(_INSTALL)
    if command == -1 or not _FLAGS.fullmatch(before, command + len(_INSTALL)):
        return None
    end = len(line) if at is None else at
    rest = line[m.end() : end]
    if end < m.end() or "#" in rest or rest.rstrip().endswith("\\"):
        return None
    return InstallParts(before, rest)


DEPTH_COMMENT = " # check judges merged rows against the default branch's history"
"""The comment the scaffold writes beside `fetch-depth: 0` and `GIT_DEPTH: "0"`."""

_HEADER = re.compile(r"^name:\s*acceptance-report\s*(?:#.*)?$")
_GITLAB_JOB = re.compile(r"^acceptance-report:\s*(?:#.*)?$")
_TOP_KEY = re.compile(r"^(?P<key>(?!-\s)[^\s#'\"](?:[^:]|:(?=\S))*|\"[^\"]+\"|'[^']+'):(?:\s|$)")
"""A column-0 key, colons in it included (`test:unit:`), and never an item of a list."""
_GITLAB_KEYWORDS = frozenset(
    "default variables include stages workflow image services cache before_script after_script "
    "spec".split()
)
"""GitLab's top-level keys that are no job, whatever they hold."""
_DOCUMENT = re.compile(r"^---(?:\s|$)")
"""The line a YAML document starts with."""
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
    """An install line is in its own block."""
    gets_install: bool
    """It has an install line, its own or one that comes from elsewhere in the file."""
    variables_index: int | None
    variables_flow: bool
    depth_index: int | None
    depth: str | None
    merged_variables: bool = False
    """Its whole `variables:` comes through a merge key: one of its own would replace it."""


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
    depths: dict[str, str | None] | None = None
    """The `GIT_DEPTH` each GitLab job gets, read through YAML; None when the text is not
    YAML, and the lines alone are read."""
    variables: dict[str, dict[Any, Any]] | None = None
    """The variables but `GIT_DEPTH` in the mapping of each GitLab job that has `variables:`,
    merge keys and aliases resolved; None when `depths` is."""
    unread: str | None = None
    """Why YAML cannot read a GitLab pipeline; None when it can."""

    def job_full(self, job: GitlabJob) -> bool:
        if self.depths is not None and job.name in self.depths:
            return _zero(self.depths[job.name])
        return _zero(job.depth) if job.depth is not None else _zero(self.top_depth)

    @property
    def shallow(self) -> tuple[str, ...]:
        """Human names of the checkout steps or jobs lacking full history (R3)."""
        if self.ci_type == "gitlab-ci":
            return tuple(
                f"job {j.name}" for j in self.jobs if j.gets_install and not self.job_full(j)
            )
        return tuple(step.name() for step in self.checkouts if not step.full)

    @property
    def unpinned(self) -> bool:
        return any(not line.pinned for line in self.installs)

    @property
    def version(self) -> int:
        return 1 if self.unpinned or self.shallow else 2


def _pinned(line: str) -> bool:
    """Whether every super-fr install on the line names a commit, the last with its tag."""
    return PIN_RE.search(line) is not None and all(
        _COMMIT.fullmatch(m["ref"]) for m in SUPER_FR_LINE.finditer(line)
    )


def consumer_pipeline_facts(text: str, ci_type: str) -> PipelineFacts:
    """The facts of a pipeline's `text` at `ci_type`'s scaffold path. Pure."""
    # A BOM before line 1 would hide the `name:` header (review p1-r3).
    lines = tuple(line.rstrip("\r") for line in text.removeprefix("\ufeff").split("\n"))
    installs = tuple(
        InstallLine(i, _pinned(line))
        for i, line in enumerate(lines)
        if not line.lstrip().startswith("#") and SUPER_FR_LINE.search(line)
    )
    if ci_type == "gitlab-ci":
        answer = _read_gitlab(split_header(text)[1])
        read, unread = (None, answer) if isinstance(answer, str) else (answer, None)
        jobs, top_depth = _gitlab_jobs(lines, {i.index for i in installs}, read)
        owned = bool(installs) and any(_GITLAB_JOB.match(line) for line in lines)
        return PipelineFacts(
            ci_type, lines, owned, installs, (), jobs, top_depth,
            read.depths if read is not None else None,
            read.variables if read is not None else None, unread,
        )  # fmt: skip
    owned = bool(installs) and any(_HEADER.match(line) for line in lines)
    return PipelineFacts(ci_type, lines, owned, installs, _checkouts(lines), (), None)


def split_header(text: str) -> tuple[str, str]:
    """The `spec:` header of a GitLab pipeline (`""` for none) and *text* with the lines of that
    header blank, so that each line keeps its number."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if _DOCUMENT.match(line) and any(before.startswith("spec:") for before in lines[:i]):
            return "\n".join(lines[:i]), "\n" * i + "\n".join(lines[i:])
    return "", text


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


@dataclass(frozen=True)
class _GitlabYaml:
    """What YAML reads in a GitLab pipeline, by top-level key."""

    depths: dict[str, str | None]
    """Each key that holds a mapping -> the `GIT_DEPTH` it gets as a job."""
    variables: dict[str, dict[Any, Any]]
    """`PipelineFacts.variables`."""
    installs: frozenset[str]
    """The jobs with an install in their scripts, their own or a shared one they take."""
    others: frozenset[str]
    """The keys that hold no mapping."""


def _gitlab_jobs(
    lines: tuple[str, ...], install_indices: set[int], read: _GitlabYaml | None
) -> tuple[tuple[GitlabJob, ...], str | None]:
    tops = [
        (i, m["key"].strip().strip("'\""))
        for i, line in enumerate(lines)
        if (m := _TOP_KEY.match(line)) is not None
    ]
    jobs: list[GitlabJob] = []
    top_depth: str | None = None
    for n, (i, name) in enumerate(tops):
        end = tops[n + 1][0] if n + 1 < len(tops) else len(lines)
        while end - 1 > i and _blank_or_comment(lines[end - 1]):
            end -= 1
        first = next((j for j in range(i + 1, end) if not _blank_or_comment(lines[j])), None)
        child = None if first is None else _indent(lines[first])
        holds = any(i < k < end for k in install_indices)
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
        if name in _GITLAB_KEYWORDS:
            continue
        if read is not None and name in read.others:
            continue
        if read is None and first is not None and _LIST_ITEM.match(lines[first]):
            continue
        var_index, flow, depth_index, depth = _variables(lines, i + 1, end, child)
        jobs.append(
            GitlabJob(
                name=name,
                index=i,
                end=end,
                holds_install=holds,
                gets_install=holds or (read is not None and name in read.installs),
                variables_index=var_index,
                variables_flow=flow,
                depth_index=depth_index,
                depth=depth,
                merged_variables=var_index is None and read is not None and name in read.variables,
            )
        )
    return tuple(jobs), top_depth


_REPORT_JOB = "acceptance-report"

_UNSET = object()


@dataclass(frozen=True)
class _Reference:
    """GitLab's `!reference [job, key, …]`: the value at that place of the file."""

    path: tuple[str, ...]

    def value(self, doc: dict[Any, Any]) -> object:
        at: object = doc
        for key in self.path:
            at = at.get(key) if isinstance(at, dict) else None
        return at


_HOPS = 10
"""How many `!reference` GitLab follows, one from another."""


def _followed(doc: dict[Any, Any], value: object) -> object:
    for _ in range(_HOPS):
        if not isinstance(value, _Reference):
            return value
        value = value.value(doc)
    return None


def _depth_in(doc: dict[Any, Any], variables: object) -> object:
    """The `GIT_DEPTH` a `variables:` mapping of *doc* sets (a scalar, or the `value:` of a
    mapping), as text; `_UNSET` when it sets none."""
    variables = _followed(doc, variables)
    if not isinstance(variables, dict) or "GIT_DEPTH" not in variables:
        return _UNSET
    value = _followed(doc, variables["GIT_DEPTH"])
    if isinstance(value, dict):
        value = value.get("value")
    return None if value is None else str(value)


def _parents(doc: dict[Any, Any], name: str) -> list[str]:
    """The jobs of the file that job *name* `extends:`, the last named, which wins, first."""
    named = doc[name].get("extends")
    names = [named] if isinstance(named, str) else named if isinstance(named, list) else []
    return [p for p in reversed(names) if isinstance(p, str) and isinstance(doc.get(p), dict)]


def _parents_first(doc: dict[Any, Any]) -> dict[str, list[str]]:
    """Each job -> its `_parents`, a job after all of them. In a cycle, which GitLab refuses,
    one job comes before a parent. The stack is a list, for a chain may be longer than Python's
    own is deep."""
    out: dict[str, list[str]] = {}
    entered: dict[str, list[str]] = {}
    stack = [name for name, job in doc.items() if isinstance(name, str) and isinstance(job, dict)]
    while stack:
        name = stack[-1]
        if name not in entered:
            entered[name] = _parents(doc, name)
            stack += [p for p in entered[name] if p not in entered]
        else:
            stack.pop()
            out.setdefault(name, entered[name])
    return out


def _nearest(
    doc: dict[Any, Any], jobs: dict[str, list[str]], read: Callable[[dict[Any, Any]], object]
) -> dict[str, object]:
    """Each of *jobs* (`_parents_first`) -> what *read* finds in it, else in the jobs it
    `extends:`, each with its own parents before the next, as GitLab merges them. Each job is
    read once, for parents may share theirs."""
    out: dict[str, object] = {}
    for name, parents in jobs.items():
        found = read(doc[name])
        if found is _UNSET:
            brought = (out.get(p, _UNSET) for p in parents)
            found = next((v for v in brought if v is not _UNSET), _UNSET)
        out[name] = found
    return out


def _inherit(what: str) -> Callable[[dict[Any, Any]], object]:
    """What a job's `inherit:` says of *what*, `default` or `variables`."""

    def read(job: dict[Any, Any]) -> object:
        inherit = job.get("inherit")
        return inherit[what] if isinstance(inherit, dict) and what in inherit else _UNSET

    return read


def _lets_in(inherit: object, key: str) -> bool:
    return inherit is _UNSET or inherit is True or (isinstance(inherit, list) and key in inherit)


_SCRIPTS = ("before_script", "script", "after_script")


def _install_lines(doc: dict[Any, Any], script: object) -> set[str]:
    """The super-fr install lines of *script*: a string, or a list that may hold lists and
    `!reference`s to other places of *doc*."""
    parts, seen, found = [script], set[object](), set[str]()
    while parts:
        part = parts.pop()
        if isinstance(part, str):
            lines = (line.strip() for line in part.split("\n"))
            found |= {
                line for line in lines if not line.startswith("#") and SUPER_FR_LINE.search(line)
            }
        elif isinstance(part, _Reference | list):
            # each place is read once, for a list may hold itself
            at = part if isinstance(part, _Reference) else id(part)
            if at not in seen:
                seen.add(at)
                parts += part if isinstance(part, list) else [part.value(doc)]
    return found


def _reference(loader: Any, node: Any) -> _Reference | None:
    """`!reference` of a list; of anything else, which GitLab refuses, nothing."""
    path = loader.construct_sequence(node) if node.id == "sequence" else ()
    return _Reference(tuple(map(str, path))) if path else None


def _read_gitlab(text: str) -> _GitlabYaml | str:
    """*text* read through YAML with merge keys, aliases and `!reference` resolved, any other
    unknown tag read as nothing and dates as text, which no calendar has to have; or why it
    cannot be read."""
    import yaml

    from fr.yamlio import load_foreign

    class Loader(yaml.SafeLoader):
        yaml_implicit_resolvers = {
            first: [(tag, form) for tag, form in known if not tag.endswith(":timestamp")]
            for first, known in yaml.SafeLoader.yaml_implicit_resolvers.items()
        }

    Loader.add_multi_constructor("!", lambda loader, suffix, node: None)  # type: ignore[no-untyped-call]
    Loader.add_constructor("!reference", _reference)
    try:
        read = load_foreign(text, Loader)
    except yaml.YAMLError as e:
        return " ".join(str(e).split())[:200]
    if not isinstance(read, dict):
        return "it is no mapping"
    doc = {str(name): value for name, value in read.items()}
    top = _depth_in(doc, doc.get("variables"))
    default = doc.get("default")
    shared = _install_lines(doc, doc.get("before_script"))
    if isinstance(default, dict):
        shared |= _install_lines(doc, default.get("before_script"))
    jobs = _parents_first(doc)
    depths_set = _nearest(doc, jobs, lambda j: _depth_in(doc, j.get("variables")))
    lets_variables = _nearest(doc, jobs, _inherit("variables"))
    lets_default = _nearest(doc, jobs, _inherit("default"))
    scripts = [_nearest(doc, jobs, lambda j, s=s: j.get(s, _UNSET)) for s in _SCRIPTS]  # type: ignore[misc]
    # its own `before_script:` replaces the shared one; a `trigger:` job runs no script
    shuts = _nearest(
        doc, jobs, lambda j: True if "before_script" in j or "trigger" in j else _UNSET
    )
    depths: dict[str, str | None] = {}
    variables: dict[str, dict[Any, Any]] = {}
    installs: set[str] = set()
    for name in jobs:
        job = doc[name]
        if "variables" in job:
            own = _followed(doc, job["variables"])
            held = own.items() if isinstance(own, dict) else ()
            variables[name] = {k: v for k, v in held if k != "GIT_DEPTH"}
        lines = {line for s in _SCRIPTS for line in _install_lines(doc, job.get(s))}
        if name == _REPORT_JOB:
            # it reads the history: every install it runs counts, a parent's and the shared one too
            lines |= {line for got in scripts for line in _install_lines(doc, got[name])}
            if shuts[name] is _UNSET and _lets_in(lets_default[name], "before_script"):
                lines |= shared
        else:
            # one that repeats the shared script to add to it needs no more than the rest
            lines -= shared
        if lines:
            installs.add(name)
        depth = depths_set[name]
        if depth is _UNSET and _lets_in(lets_variables[name], "GIT_DEPTH"):
            depth = top
        depths[name] = None if depth is _UNSET else cast("str | None", depth)
    others = frozenset(name for name in doc if name not in depths)
    return _GitlabYaml(depths, variables, frozenset(installs), others)
