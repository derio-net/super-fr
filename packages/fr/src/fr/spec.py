"""Spec parsing + status aggregation.

Parses the `## Implementation Plans` table out of a spec markdown file
(now 4 columns: Plan | Repo | File | Depends on; no Status column),
walks each referenced plan folder, and aggregates step/phase
completion across them.

Status is computed on demand — the spec file itself never carries
state. This is the v2 design rule: "if it can be derived, don't
store it."
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

from fr import refs
from fr.gates import ENV_RE, READ_TAG_ALTERNATION, PostMergeGate, read_old_gate
from fr.parser import _PHASE_FILE_RE, PlanSchemaError, parse, read_phase
from fr.render import plan_locally_complete
from fr.types import PhaseDoc

if TYPE_CHECKING:
    from fr.ghclient import GhClient

# Reused by PlanStatus.state and the shared `_status_counts` helper.
PlanState = Literal["Not Started", "In Progress", "Complete", "Missing", "Unreachable"]

_TABLE_HEADER_RE = re.compile(r"^## Implementation Plans\s*$", re.MULTILINE)
# A row is `| col1 | col2 | col3 | col4 |`. We strip backticks for path matching.
_ROW_RE = re.compile(r"^\|(.+)\|\s*$", re.MULTILINE)


@dataclass(frozen=True)
class PlanRef:
    name: str
    repo: str  # may be "—" or "(operator action across ...)" for manual rows
    file: str  # may be "—" for manual rows
    depends_on: str  # free-form text from the table cell


@dataclass(frozen=True)
class SpecMeta:
    path: Path
    title: str
    plans: tuple[PlanRef, ...]
    # Non-fatal parse diagnostics (#379 Bug 2) — e.g. a table row whose column
    # count isn't 4. The row's data is never guessed at; it's just named here
    # and dropped from `plans`. Threaded into SpecStatus.warnings by
    # compute_status so it surfaces in `fr spec status` output.
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class PlanStatus:
    plan_ref: PlanRef
    state: PlanState
    phases_complete: int
    phases_total: int
    steps_ticked: int
    steps_total: int
    # Per-plan diagnostic — populated for non-OK states (Missing,
    # Unreachable, parse failures). `None` for healthy plans. Lets
    # consumers display the reason inline instead of cross-referencing
    # the top-level `warnings` list.
    note: str | None = None


@dataclass(frozen=True)
class SpecAggregate:
    plans_complete: int
    plans_total: int
    steps_ticked: int
    steps_total: int
    percent_complete: float


@dataclass(frozen=True)
class SpecStatus:
    spec: SpecMeta
    plans: tuple[PlanStatus, ...]
    aggregate: SpecAggregate
    warnings: tuple[str, ...]


def _strip_cell(cell: str) -> str:
    """Strip whitespace + outer backticks from a markdown table cell."""
    s = cell.strip()
    if len(s) >= 2 and s.startswith("`") and s.endswith("`"):
        return s[1:-1]
    return s


def parse_spec(spec_path: Path) -> SpecMeta:
    """Parse a spec file's `## Implementation Plans` table into PlanRefs."""
    text = spec_path.read_text()
    title_m = re.search(r"^# (.+)$", text, re.MULTILINE)
    title = title_m.group(1).strip() if title_m else spec_path.stem

    section_m = _TABLE_HEADER_RE.search(text)
    if not section_m:
        return SpecMeta(path=spec_path, title=title, plans=())

    after = text[section_m.end() :]
    rows: list[PlanRef] = []
    warnings: list[str] = []
    saw_pipe = False
    for line in after.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            saw_pipe = True
            cells = [_strip_cell(c) for c in stripped.strip("|").split("|")]
            # Skip header row + separator row — checked BEFORE the column-count
            # check below so a not-yet-migrated 5-column header/separator is
            # never itself flagged as a malformed data row (#379 Bug 2).
            first = cells[0] if cells else ""
            if first.lower() == "plan" or (first and set(first) <= {"-", " "}):
                continue
            if len(cells) != 4:
                # Fail loud, don't guess: the row's data is never parsed —
                # just named and skipped. Points at the fixer this repo
                # already has for a wrong column count (`fr migrate v1-to-v2`)
                # rather than `fr repair`, which only normalizes a
                # differently-labeled 4-column header.
                warnings.append(
                    f"{spec_path.name}: row {stripped!r} has {len(cells)} columns, "
                    f"expected 4 (Plan | Repo | File | Depends on) — skipped. If "
                    f"this spec predates the v2 migration, run "
                    f"`fr migrate v1-to-v2`."
                )
                continue
            rows.append(
                PlanRef(
                    name=cells[0],
                    repo=cells[1],
                    file=cells[2],
                    depends_on=cells[3],
                )
            )
        elif saw_pipe and stripped == "":
            break
    return SpecMeta(path=spec_path, title=title, plans=tuple(rows), warnings=tuple(warnings))


def _resolve_local_plan_dir(plan_ref: PlanRef, repo_root: Path) -> Path | None:
    """Resolve the plan's File cell to a local directory, if same-repo.

    Delegates to `fr.refs.resolve_plan_ref` (2026-06-06 spec-path-repair
    design): the cell may be a bare slug (canonical), an active /
    `implemented/` / legacy `archived-plans/` path, or a backticked
    annotated cell — every form resolves against every lifecycle root,
    active first. An exact on-disk path wins before normalization.

    Cross-repo / manual-action rows return None here — a cross-repo plan is
    resolved remotely by `compute_status` via the gh contents API (when a
    GhClient is supplied); a manual row has no plan file to resolve.
    """
    if not plan_ref.file or plan_ref.file in ("—", "-"):
        return None
    candidate = repo_root / plan_ref.file
    if candidate.is_dir():
        return candidate
    res = refs.resolve_plan_ref(plan_ref.file, repo_root)
    if res.path is not None:
        return res.path
    # v1 flat-plan refs (.md files) and other exact file refs still resolve.
    if str(candidate).endswith("/"):
        return None
    return candidate if candidate.exists() else None


def _status_counts(phases: Sequence[PhaseDoc]) -> tuple[PlanState, int, int, int, int]:
    """(state, phases_complete, phases_total, steps_ticked, steps_total).

    The per-plan status arithmetic shared by compute_status's local and
    cross-repo branches, so the two can't diverge. `plan_locally_complete`
    is the same phase-completion predicate the dispatch guard and the
    archive gate use.
    """
    steps_total = sum(len(t.steps) for p in phases for t in p.tasks)
    steps_ticked = sum(1 for p in phases for ss in p.state.steps.values() if ss.state in ("x", "-"))
    phases_complete = sum(1 for p in phases if plan_locally_complete(p))
    phases_total = len(phases)
    state: PlanState
    if steps_total == 0:
        state = "Not Started"
    elif phases_complete == phases_total:
        state = "Complete"
    elif steps_ticked > 0 or phases_complete > 0:
        state = "In Progress"
    else:
        state = "Not Started"
    return state, phases_complete, phases_total, steps_ticked, steps_total


def _resolve_remote_plan_phases(
    gh: GhClient,
    repo: str,
    file_cell: str,
    cache: dict[tuple[str, str], list[PhaseDoc] | None],
) -> list[PhaseDoc] | None:
    """Resolve a cross-repo plan's phases via the gh contents API, or None.

    Probes the active / implemented / legacy path variants (active first, per
    `refs.PLAN_KINDS`) and returns the parsed phases of the first folder that
    looks like a v2 plan (contains `_meta.yaml`). A merged-but-not-yet-archived
    plan is read from `plans/` (current progress); an archived one from
    `implemented/plans/` (its final, complete state).

    `_meta.yaml` itself is never fetched — status needs only the phase docs,
    and skipping it avoids coupling remote resolution to the parser's
    `fr_version` gate. Memoized per run on `(repo, slug)`, negatives included.
    Returns None for a non-`owner/repo` cell or when no variant resolves;
    gh/parse errors propagate to the caller, which degrades the row.
    """
    from fr.migrate import _archive_path_variants

    if "/" not in repo:
        return None
    slug = refs.plan_slug(file_cell)
    if not slug:
        return None
    key = (repo, slug)
    if key in cache:
        return cache[key]

    result: list[PhaseDoc] | None = None
    try:
        for path in _archive_path_variants(file_cell):
            if path is None:
                continue
            names = gh.list_dir(repo, path)
            if "_meta.yaml" not in names:
                continue
            phases: list[PhaseDoc] = []
            for name in sorted(n for n in names if _PHASE_FILE_RE.match(n)):
                raw = gh.read_file(repo, f"{path}/{name}")
                phases.append(read_phase(Path(path) / name, raw))
            result = phases
            break
    except Exception:
        # Cache the negative before re-raising so a second row with the same
        # (repo, slug) degrades from the memo instead of re-hitting the network;
        # the caller still catches this to build the failure note (review #1).
        cache[key] = None
        raise

    cache[key] = result
    return result


def compute_status(spec: SpecMeta, repo_root: Path, gh: GhClient | None = None) -> SpecStatus:
    """Aggregate plan statuses for the spec.

    Same-repo plans resolve on the local filesystem. A plan whose folder
    doesn't resolve locally (the normal multi-repo shape) is resolved via the
    gh contents API when `gh` is supplied — its remote `NN.yaml` files are read
    and given the exact same phase/step arithmetic as a local plan, so it
    counts toward `plans_complete` and the aggregate. When `gh` is absent
    (`--no-gh` / offline) or the remote read fails, the row degrades to
    `Unreachable` — never a silent pass. Contents-API results are memoized per
    call, keyed on `(repo, slug)`.
    """
    plan_statuses: list[PlanStatus] = []
    # Seed with the spec's own parse-time diagnostics (#379 Bug 2) so a
    # malformed table row surfaces here too, not just from parse_spec.
    warnings: list[str] = list(spec.warnings)
    plans_complete = 0
    total_steps_ticked = 0
    total_steps_total = 0
    remote_cache: dict[tuple[str, str], list[PhaseDoc] | None] = {}

    for ref in spec.plans:
        local = _resolve_local_plan_dir(ref, repo_root)
        if local is None:
            # Either manual-action row (file == "—") or cross-repo
            if ref.file in ("—", "-", ""):
                plan_statuses.append(
                    PlanStatus(
                        plan_ref=ref,
                        state="Not Started",  # placeholder for manual rows
                        phases_complete=0,
                        phases_total=0,
                        steps_ticked=0,
                        steps_total=0,
                        note="manual / informational row (no plan file)",
                    )
                )
                continue

            # Cross-repo: resolve via the gh contents API when a client is
            # given (same capability `fr archive` uses); degrade to Unreachable
            # when absent / offline / not found / read failure.
            remote_phases: list[PhaseDoc] | None = None
            fail_note: str | None = None
            if gh is not None:
                try:
                    remote_phases = _resolve_remote_plan_phases(
                        gh, ref.repo, ref.file, remote_cache
                    )
                except Exception as e:  # noqa: BLE001 — any gh/parse failure degrades the row
                    fail_note = f"cross-repo read of {ref.repo} failed: {e}"

            if remote_phases is not None:
                state, phases_complete, phases_total, steps_ticked, steps_total = _status_counts(
                    remote_phases
                )
                if state == "Complete":
                    plans_complete += 1
                total_steps_ticked += steps_ticked
                total_steps_total += steps_total
                plan_statuses.append(
                    PlanStatus(
                        plan_ref=ref,
                        state=state,
                        phases_complete=phases_complete,
                        phases_total=phases_total,
                        steps_ticked=steps_ticked,
                        steps_total=steps_total,
                        note=f"resolved via gh contents API ({ref.repo})",
                    )
                )
                continue

            if gh is None:
                note = (
                    f"file {ref.file!r} is cross-repo ({ref.repo}); "
                    f"run without --no-gh to resolve it via the gh contents API"
                )
            elif fail_note is not None:
                note = fail_note
            else:
                note = f"plan {ref.file!r} not found in {ref.repo} via the gh contents API"
            warnings.append(f"plan {ref.name!r}: {note}.")
            plan_statuses.append(
                PlanStatus(
                    plan_ref=ref,
                    state="Unreachable",
                    phases_complete=0,
                    phases_total=0,
                    steps_ticked=0,
                    steps_total=0,
                    note=note,
                )
            )
            continue

        if not local.is_dir():
            note = f"file {ref.file!r} does not exist as a folder (resolved to {local})"
            warnings.append(f"plan {ref.name!r}: {note}.")
            plan_statuses.append(
                PlanStatus(
                    plan_ref=ref,
                    state="Missing",
                    phases_complete=0,
                    phases_total=0,
                    steps_ticked=0,
                    steps_total=0,
                    note=note,
                )
            )
            continue

        try:
            # spec §3.E.1: this is a historical read, not execution — an
            # archived plan is never migrated (spec §2 non-goal; the one
            # exception, `drop-vk-version`, removes a retired key) and may
            # carry an `fr_version` ceiling that excludes the installed
            # major. Enforcing that ceiling here would degrade every such
            # plan to `state="Missing"` rather than reporting what actually
            # shipped. Execution paths (`fr apply`, `fr_dispatch`,
            # `fr pickup`) call `parse()` with the enforcing default — this
            # is the one place that opts out.
            plan = parse(local, enforce_fr_version=False)
        except PlanSchemaError as e:
            note = f"parse error: {e}"
            warnings.append(f"plan {ref.name!r}: {note}")
            plan_statuses.append(
                PlanStatus(
                    plan_ref=ref,
                    state="Missing",
                    phases_complete=0,
                    phases_total=0,
                    steps_ticked=0,
                    steps_total=0,
                    note=note,
                )
            )
            continue

        state, phases_complete, phases_total, steps_ticked, steps_total = _status_counts(
            plan.phases
        )
        if state == "Complete":
            plans_complete += 1
        total_steps_ticked += steps_ticked
        total_steps_total += steps_total

        plan_statuses.append(
            PlanStatus(
                plan_ref=ref,
                state=state,
                phases_complete=phases_complete,
                phases_total=phases_total,
                steps_ticked=steps_ticked,
                steps_total=steps_total,
            )
        )

    pct = (total_steps_ticked / total_steps_total * 100.0) if total_steps_total else 0.0
    aggregate = SpecAggregate(
        plans_complete=plans_complete,
        plans_total=len(spec.plans),
        steps_ticked=total_steps_ticked,
        steps_total=total_steps_total,
        percent_complete=round(pct, 1),
    )
    return SpecStatus(
        spec=spec,
        plans=tuple(plan_statuses),
        aggregate=aggregate,
        warnings=tuple(warnings),
    )


_STATE_ICON = {
    "Not Started": "⚪",
    "In Progress": "🟡",
    "Complete": "✅",
    "Missing": "❌",
    "Unreachable": "🔒",
}


def render_status_md(status: SpecStatus, name: str | None = None) -> str:
    """Format SpecStatus as the markdown body for the GHA comment, headed by *name* (default:
    the spec's path)."""
    spec_rel = name if name is not None else status.spec.path
    lines: list[str] = []
    lines.append(f"**Spec progress** — `{spec_rel}`")
    lines.append("")
    lines.append("| Plan | Repo | Status |")
    lines.append("|---|---|---|")
    for ps in status.plans:
        icon = _STATE_ICON.get(ps.state, "?")
        if ps.state == "In Progress":
            stat = (
                f"{icon} {ps.state} ({ps.phases_complete}/{ps.phases_total} phases, "
                f"{ps.steps_ticked}/{ps.steps_total} steps)"
            )
        elif ps.state == "Complete":
            stat = f"{icon} {ps.state} ({ps.phases_total}/{ps.phases_total} phases)"
        else:
            stat = f"{icon} {ps.state}"
        lines.append(f"| {ps.plan_ref.name} | {ps.plan_ref.repo} | {stat} |")
    lines.append("")
    agg = status.aggregate
    lines.append(
        f"**Spec aggregate:** {agg.plans_complete}/{agg.plans_total} plans complete "
        f"({agg.percent_complete}% of total steps)."
    )
    if status.warnings:
        lines.append("")
        lines.append("**Warnings:**")
        for w in status.warnings:
            lines.append(f"- {w}")
    return "\n".join(lines)


# --- Test Plan steps (spec 2026-10-11-debt-engine §E, R17) -----------------

TEST_PLAN_HEADING = "## Test Plan"
"""The ONE spelling of the section fr reads (super-fr#1315): exactly this line,
unnumbered and with no suffix, even in a spec whose other sections are numbered.
Every reader goes through `find_test_plan_heading`; nothing else spells it."""
EMPTY_TEST_PLAN = "(Test Plan section has no steps)"
_SECTION_RE = re.compile(r"^" + re.escape(TEST_PLAN_HEADING) + r"\s*$")
_NEXT_SECTION_RE = re.compile(r"^#{1,2} ", re.MULTILINE)
_CHILD_HEADING_RE = re.compile(r"^#{3,6}(?:[ \t]|$)")
_CANDIDATE_RE = re.compile(r"^(#{1,3})\s+(\S.*?)\s*$")
"""A `#`/`##`/`###` heading: the levels a writer might give the section."""
_NUMBER_PREFIX_RE = re.compile(r"^(?:§\s*)?\d+(?:\.\d+)*[.)]?\s+")
"""A section number a writer puts before the name: `6.`, `6)`, `§6`, `6.1`."""
_PAREN_SUFFIX_RE = re.compile(r"\s*\([^()]*\)$")
"""A trailing parenthetical: `(post-merge, operator-driven)`."""


@dataclass(frozen=True)
class TestPlanHeading:
    """Where a spec's Test Plan heading is: `line` is the 0-based index in the spec's
    `splitlines()`, `text` the heading as written, `exact` whether it is
    `TEST_PLAN_HEADING` itself (False: a near-miss, which every reader refuses)."""

    __test__ = False  # not a pytest test class

    line: int
    text: str
    exact: bool


class TestPlanHeadingError(Exception):
    """A spec whose Test Plan heading is a near-miss of `## Test Plan`.

    Deliberately NOT a `ValueError`: several callers read a `ValueError` as "nothing
    here", and a near-miss read as nothing is exactly the defect (super-fr#1315)."""

    __test__ = False  # not a pytest test class

    def __init__(self, heading: TestPlanHeading, source: object = None) -> None:
        self.heading = heading
        self.source = source
        super().__init__(near_miss_message(heading, source))


def near_miss_message(heading: TestPlanHeading, source: object = None) -> str:
    """`<file>:<line>: …` naming the heading and the fix; `line <n>` with no file."""
    where = f"{source}:{heading.line + 1}" if source is not None else f"line {heading.line + 1}"
    return (
        f"{where}: heading {heading.text.strip()!r} is not the Test Plan section fr reads — "
        f'rename it to "{TEST_PLAN_HEADING}" (exactly: unnumbered, no suffix), or fr sees '
        "no Test Plan and holds nothing for it"
    )


def _is_near_miss(line: str) -> bool:
    m = _CANDIDATE_RE.match(line)
    if m is None:
        return False
    name = _NUMBER_PREFIX_RE.sub("", m.group(2))
    name = _PAREN_SUFFIX_RE.sub("", name)
    return name.casefold() == "test plan"


def find_test_plan_heading(text: str | list[str]) -> TestPlanHeading | None:
    """The spec's Test Plan heading: the exact one, else the first near-miss (a `#`
    to `###` heading that reads `test plan` once a section number and a trailing
    parenthetical are stripped and case is folded), else `None`. Headings inside a
    code fence are not headings. *text* may be the spec or its `splitlines()`."""
    lines = text.splitlines() if isinstance(text, str) else text
    fence: str | None = None
    near: TestPlanHeading | None = None
    for i, raw in enumerate(lines):
        fence = _fence_after(raw, fence)
        if fence is not None:
            continue
        line = raw.rstrip("\r\n")
        if _SECTION_RE.match(line):
            return TestPlanHeading(i, line.rstrip(), True)
        if near is None and _is_near_miss(line):
            near = TestPlanHeading(i, line.rstrip(), False)
    return near


_ITEM_RE = re.compile(r"^(?:\d+[.)]|[-*])\s+(.*)$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
"""A line that opens or closes a code fence: anchored, so a fence mid-prose never does."""


def _fence_after(line: str, fence: str | None) -> str | None:
    """Only a bare run of the opening character, at least as long, closes a fence."""
    if not FENCE_RE.match(line):
        return fence
    stripped = line.strip()
    if fence is None:
        info = stripped.lstrip(stripped[0])
        if stripped[0] == "`" and "`" in info:
            return None  # A backtick fence cannot have backticks in its info string.
        return stripped[: len(stripped) - len(info)]
    if stripped.startswith(fence) and not stripped.strip(fence[0]):
        return None
    return fence


StepGate = PostMergeGate
_TAG_RE = re.compile(rf"^\[((?:{READ_TAG_ALTERNATION})(?:@{ENV_RE.pattern})?)\]\s+(\S.*)$")
"""A step's gate tag (spec 2026-10-22-fr-ops R12): exactly `[ops-post]` or `[tester]` (or
the old name, read through `read_old_gate`, R29b)
leading the item, then whitespace, or a gate instance, `[tester@<env>]` (spec
2026-11-29-tester-gate-walker R2). A checkbox or a Markdown link is not one."""


_POINTER_RE = re.compile(r"^\(op:\s*(?P<id>[A-Za-z0-9][\w.-]*)\)\s+(?P<rest>\S.*)$")
"""A step's op pointer (spec 2026-11-01-ops-gate-probes R6): `(op: <id>)` leading the
text, after the optional gate tag, then whitespace. Anywhere else it stays text."""

_PROBE_RE = re.compile(
    r"^\(probe:\s*(?P<ids>[A-Za-z0-9][\w.-]*(?:\s*,\s*[A-Za-z0-9][\w.-]*)*)\s*\)\s+(?P<rest>\S.*)$"
)
"""A step's probe pointer (spec 2026-11-29-tester-gate-walker R18): `(probe: <id>[, <id>…])`
after the optional gate tag and op pointer, before or after the rows pointer."""

_ROWS_RE = re.compile(
    r"^\(rows:\s*(?P<ids>[A-Za-z0-9][\w.-]*(?:\s*,\s*[A-Za-z0-9][\w.-]*)*)\s*\)\s+(?P<rest>\S.*)$"
)
"""A step's rows pointer (spec 2026-11-27-ops-gate-truth R7): `(rows: <id>[, <id>…])`
after the optional gate tag and op pointer, then whitespace. Ids take the op id's
characters; a blank id leaves the whole pointer as text, as does one anywhere else."""


@dataclass(frozen=True)
class Step:
    """One Test Plan step: its position (1-based), its text (one line, the gate tag and
    the op and rows pointers removed), the gate its literal tag names, if any (R12), the
    op its pointer names, if any (R6), the rows its rows pointer names (ops-gate-truth
    R7), and the item's lines as written, fences included (R2).

    `raw` is not compared: two steps reading the same are the same step."""

    n: int
    text: str
    gate: str | None = None
    """The gate instance its tag names (`tester`, `ops-post@prod`), if any."""
    raw: tuple[str, ...] = field(default=(), compare=False)
    op: str | None = None
    line: int | None = field(default=None, compare=False)
    """The 0-based index, in the spec's `splitlines()`, of the item's first line; `None`
    for the one step of a section with no list item. Not compared."""
    rows: tuple[str, ...] = ()
    """The acceptance rows its `(rows: …)` pointer names (R7), in order; empty for none."""
    probes: tuple[str, ...] = ()
    """The probes its `(probe: …)` pointer names (tester-gate-walker R18), in order."""


def _step(n: int, text: str, raw: tuple[str, ...] = (), line: int | None = None) -> Step:
    gate: str | None = None
    if (tag := _TAG_RE.match(text)) is not None:
        gate, text = read_old_gate(tag.group(1)), tag.group(2)
    op: str | None = None
    if (pointer := _POINTER_RE.match(text)) is not None:
        op, text = pointer.group("id"), pointer.group("rest")
    probes: tuple[str, ...] = ()
    if (named := _PROBE_RE.match(text)) is not None:
        probes = tuple(i.strip() for i in named.group("ids").split(","))
        text = named.group("rest")
    rows: tuple[str, ...] = ()
    if (named := _ROWS_RE.match(text)) is not None:
        rows = tuple(i.strip() for i in named.group("ids").split(","))
        text = named.group("rest")
    if not probes and (named := _PROBE_RE.match(text)) is not None:
        probes = tuple(i.strip() for i in named.group("ids").split(","))
        text = named.group("rest")
    return Step(n, text, gate, raw, op, line, rows, probes)


def _test_plan_span(lines: list[str], source: object = None) -> tuple[int, int] | None:
    """`(start, end)` line indexes of the Test Plan body in `lines`, fences tracked.
    `TestPlanHeadingError` (naming *source*) when the heading is a near-miss."""
    heading = find_test_plan_heading(lines)
    if heading is None:
        return None
    if not heading.exact:
        raise TestPlanHeadingError(heading, source)
    fence: str | None = None
    for i in range(heading.line + 1, len(lines)):
        line = lines[i]
        fence = _fence_after(line, fence)
        if fence is None and _NEXT_SECTION_RE.match(line):
            return heading.line + 1, i
    return heading.line + 1, len(lines)


def test_plan_section(text: str, *, source: object = None) -> str | None:
    """The body of a spec's `## Test Plan` section, or `None` when it has none.

    Scanned line by line with code fences tracked (review p3-r2): a `## Test
    Plan` inside a fence never starts the section, and a `# comment` inside a
    fence never ends it — only a real `#`/`##` heading does. A near-miss heading
    raises `TestPlanHeadingError` naming *source* (super-fr#1315)."""
    lines = text.splitlines(keepends=True)
    span = _test_plan_span(lines, source)
    return None if span is None else "".join(lines[span[0] : span[1]])


def test_plan_steps(text: str, *, source: object = None) -> list[Step]:
    """Every top-level list item under `## Test Plan` is a step, numbered by
    position, its continuation lines joined (R17). A section with no list item
    is ONE step: its prose. No section, no steps.

    A continuation is an indented line, or an unindented line directly under
    the item (a lazy continuation); an unindented line after a blank line is
    section prose and ends the item. An unindented child heading ends the item
    but not the section. Inside a code fence neither headings nor items count.
    A near-miss heading raises `TestPlanHeadingError` naming *source*.
    """
    all_lines = text.splitlines(keepends=True)
    span = _test_plan_span(all_lines, source)
    if span is None:
        return []
    section = "".join(all_lines[span[0] : span[1]])
    items: list[list[str]] = []
    raws: list[list[str]] = []
    starts: list[int] = []
    prose: list[str] = []
    current: list[str] | None = None
    blank = False
    fence: str | None = None
    for offset, line in enumerate(section.splitlines()):
        fence = _fence_after(line, fence)
        stripped = line.strip()
        if not stripped:
            blank = True
            continue
        indented = line[:1] in (" ", "\t")
        m = None if (fence or indented) else _ITEM_RE.match(line)
        if m is not None:
            current = [m.group(1)]
            items.append(current)
            raws.append([line])
            starts.append(span[0] + offset)
        elif (
            current is not None
            and (indented or not blank)
            and (fence or not _CHILD_HEADING_RE.match(line))
        ):
            current.append(stripped)
            raws[-1].append(line)
        else:
            current = None
            prose.append(stripped)
        blank = False
    if not items:
        return [Step(1, " ".join(" ".join(prose).split()) or EMPTY_TEST_PLAN)]
    return [
        _step(i, " ".join(" ".join(parts).split()), tuple(raw), at)
        for i, (parts, raw, at) in enumerate(zip(items, raws, starts, strict=True), 1)
    ]


NOTHING_TO_WALK: Final = "nothing to walk"
"""The words a Test Plan step starts with, after its gate tag and pointers, when it
declares that it has nothing to walk (spec 2026-12-03-metadata-off-product-branch R10)."""


_NOTHING_TO_WALK_RE: Final = re.compile(rf"{NOTHING_TO_WALK}\b", re.IGNORECASE)


def declares_nothing_to_walk(step: Step) -> bool:
    """Whether *step* declares nothing to walk: a step no gate owns (no gate tag, no op or
    probe pointer) whose text, its rows pointer removed, starts with the words `Nothing to
    walk` (any case, ending on a word boundary). `deliver` records the outcome "not
    applicable" for such a step, so the close-out never holds on it. A step a gate owns
    is that gate's to walk: deliver never discharges it (review p5-r2)."""
    if step.gate is not None or step.op is not None or step.probes:
        return False
    return _NOTHING_TO_WALK_RE.match(step.text.strip()) is not None


_NONE_RE: Final = re.compile(r"none\s*(?:[:;.(—–]|-\s|$)", re.IGNORECASE)
"""How a step that means "there is no step" starts: the word alone, or closed by punctuation.
`None of the pages may break` and `None-root users` are steps."""


def test_plan_refusal(text: str, spec_rel: str) -> str | None:
    """Why the spec *text*'s Test Plan is not one fr can close out (gh#2216), or None: a section
    with no list item that does not declare `Nothing to walk`, or a listed step no gate owns
    that says `None: ...`. fr reads both as an open step, which holds the close-out after the
    merge until a person records it, so the author is told before delivery. A merged spec is
    never asked: it keeps `fr closeout outcome --na`. A near-miss heading is another check's."""
    try:
        steps = test_plan_steps(text)
    except TestPlanHeadingError:
        return None
    unread = [
        s
        for s in steps
        if not declares_nothing_to_walk(s)
        and (
            s.line is None
            or (s.gate is None and s.op is None and not s.probes and _NONE_RE.match(s.text))
        )
    ]
    if not unread:
        return None
    said = unread[0].text
    said = said if len(said) <= 80 else f"{said[:79]}…"  # noqa: PLR2004
    return (
        f"{spec_rel}: its `{TEST_PLAN_HEADING}` says {said!r}, which fr reads as an open step "
        "that holds the close-out after the merge. Write each check as a list item "
        "(`1. <what to do and see>`), or, when nothing is left to check after the merge, the one "
        "line `Nothing to walk: <reason>`"
    )


test_plan_refusal.__test__ = False  # type: ignore[attr-defined]  # not a pytest test
test_plan_steps.__test__ = False  # type: ignore[attr-defined]  # not a pytest test
test_plan_section.__test__ = False  # type: ignore[attr-defined]
