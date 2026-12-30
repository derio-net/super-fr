"""`deliver`'s PR body, rendered by fr (spec
`2026-09-25-lean-cost-aware-process-design.md` §5.C.4).

The orchestrator used to assemble the PR body by hand from `fr journal render`,
`fr run cost` and `fr plan proportionality` — and PR #612 shipped with no
out-of-scope section at all. So fr renders it: in-scope findings from both of
the run's journals, the out-of-scope ones (or "None."), the proportionality
report and the cost table. The agent passes the file to the PR; `resolve`
then reads the LIVE body back through `fr.gh` and refuses `deliver` while a
required section is missing.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts.emitted import place_of
from fr.artifacts.paths import emitted_path, plan_id
from fr.config.space import rel as config_rel
from fr.journal.model import (
    JournalEntry,
    JournalParseError,
    effective_finding_states,
    known_open_defects,
    leftover_ids,
    parse_journal,
    read_journal,
    spec_journal_slug,
    superseded,
)
from fr.run.witness import Witness, parse_witness
from fr.spec import TEST_PLAN_HEADING

if TYPE_CHECKING:
    from fr.acceptance.model import Matrix, Row
    from fr.ghclient import GhClient
    from fr.issue_relations import CloseVerdict, QualifiedIssue
    from fr.lenses.accumulate import LensEntry
    from fr.ops.model import Op
    from fr.run.cost import PhaseRow, Summary
    from fr.run.model import RunState
    from fr.settings.model import Settings
    from fr.usage.file import SessionEntry
    from fr.verification.exit import Exit
    from fr.verification.model import StrategyManifest
    from fr.verification.rows import SpecVerification

__all__ = [
    "BODY_SIZE_LIMIT",
    "HEADING_PLAN",
    "HEADING_REQUIREMENTS",
    "HEADING_TEST_PLAN",
    "PrBodyRefused",
    "OWED_ROW_STATUSES",
    "HEADING_OWED_DISCHARGED",
    "HEADING_SHAPE",
    "HEADING_TESTS",
    "OWED_NOT_APPLICABLE",
    "DischargedOwed",
    "UnreadableDischargeError",
    "FR_MARKER_PREFIXES",
    "PR_BODY_NAME",
    "PR_SECTION_HEADINGS",
    "REQUIRED_SECTIONS",
    "Leftover",
    "PrematureClose",
    "UnreadableJournalError",
    "closing_refs",
    "discharged_owed",
    "durable_pr_body_path",
    "fr_markers",
    "handwritten_after_merge",
    "held_issues",
    "holds_open_for_run",
    "issue_refs",
    "missing_sections",
    "normalize_issue_ref",
    "pre_merge_owed_lines",
    "premature_closes",
    "prerelease_route",
    "referenced_refs",
    "render_out_of_scope",
    "render_owed_discharged",
    "render_pr_body",
    "required_sections",
    "run_held_issues",
    "run_narrowings",
    "shared_closing_keywords",
    "unaccounted",
    "walk_command",
]

PR_BODY_NAME = "pr-body.md"

HEADING_SHAPE = "## Shape of the change"

HEADING_TESTS = "## Tests"
"""Rendered when the run recorded suite evidence; never required."""

HEADING_REQUIREMENTS = "## Requirements"
HEADING_TEST_PLAN = TEST_PLAN_HEADING
HEADING_PLAN = "## Plan"

BODY_SIZE_LIMIT = 60_000
"""The characters a rendered body may hold before it is cut (spec
2026-12-03-metadata-off-product-branch R18): GitHub refuses a body over 65,536."""

REQUIRED_SECTIONS = (
    HEADING_REQUIREMENTS,
    "## Findings",
    "## Out-of-scope findings",
    HEADING_SHAPE,
    "## Pre-merge verification owed",
    "## Post-merge verification owed",
    "## Manual operations",
    "## PR settle",
    "## Proportionality",
    "## Cost",
)
"""The headings a delivered PR's body must carry, in order. `Requirements` (spec
2026-12-03-metadata-off-product-branch R17, R18) the spec's table, which a reviewer cannot
diff when the spec lives off the product branch; `Test Plan` and `Plan` follow it
in the render but are not required. `Post-merge
verification owed` (spec 2026-09-28 §F) lists the acceptance rows only a live
run after merge can move; `Pre-merge verification owed` (spec
2026-10-06-verification-strategies §D, R12) the operator-driven ones to walk
before it, each with its exact walk command; `Manual operations` (spec
2026-10-22-fr-ops R13) the plan's ops with their recorded state, `None.` when
it has none; `PR settle` (spec 2026-11-23-pr-readiness-wait R7) each `git.settle` key's
effective mode, its source and an override's reason; `Shape of the change` (spec
2026-11-24-show-me-visuals R10) the run's shape file, or why there is none."""

PR_SECTION_HEADINGS: Mapping[str, str] = {
    "proportionality": "## Proportionality",
    "cost": "## Cost",
    "settle": "## PR settle",
}
"""The `forge.pr_sections` keys and the one heading each turns off (spec
2026-11-28-alacarte-settings R4). No other heading is configurable."""


def required_sections(settings: Settings) -> tuple[str, ...]:
    """`REQUIRED_SECTIONS` minus the headings `forge.pr_sections` turns off, in order (R5)."""
    off = {
        heading
        for key, heading in PR_SECTION_HEADINGS.items()
        if getattr(settings.forge.pr_sections, key) == "off"
    }
    return tuple(h for h in REQUIRED_SECTIONS if h not in off)


def _body_settings(repo_root: Path) -> Settings:
    """The settings the render reads, built-in defaults when they cannot be read: the
    settings' own gates refuse an unreadable file, never the render."""
    from fr.settings import SettingsError, load_settings
    from fr.settings.model import parse_settings

    try:
        return load_settings(repo_root).settings
    except SettingsError:
        return parse_settings({}, source="defaults")


HEADING_RELEASE_NOTE = "## Release note"
"""The bump and summary of the feature's change fragment (spec 2026-12-09-quiet-cutover R54);
never required, like the lenses: an older live body that lacks it still passes."""

HEADING_KNOWN_DEFECTS = "## Known open defects"
"""The findings the operator marked as follow-ups at a review's limit of rounds (spec
2026-12-batch-review-convergence R8), ahead of the other findings and never cut for size.
Rendered only when there is one, so never required."""

HEADING_REVIEW_LENSES = "## Review lenses"
"""Rendered after the findings sections, never required: a live body older than the
section must still pass `missing_sections` (spec 2026-11-12-review-lenses R12)."""

_CLOSED_OUT = frozenset({"out-of-scope", "deferred"})

LENS_CONFIG = config_rel("lenses")
"""The repo's lens config, `.fr/lenses.yaml` in its configuration space."""


def missing_sections(body: str, required: Sequence[str] = REQUIRED_SECTIONS) -> list[str]:
    """The `required` headings `body` does not carry (a heading is a line).
    `deliver` adds `## Historical reviews` to the static set when the run has
    any (spec 2026-10-05-run-upgrade-midflight §D, R9)."""
    lines = {line.strip() for line in body.splitlines()}
    return [h for h in required if h not in lines]


# GitHub's closing keywords. Each closes the ONE reference directly after it.
_KEYWORD = re.compile(r"\b(close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b", re.IGNORECASE)
_KEYWORD_BEFORE = re.compile(rf"{_KEYWORD.pattern}\s*:?\s*$", re.IGNORECASE)
_ISSUE_REF = re.compile(r"https?://\S+?/issues/\d+\b|(?<![\w/])(?:[\w.-]+/[\w.-]+)?#\d+\b")
_ISSUE_REF_GITHUB = re.compile(rf"{_ISSUE_REF.pattern}|(?<![\w/-])(?i:gh)-\d+\b")
"""`_ISSUE_REF` plus GitHub's `GH-<n>` (case-insensitive): every spelling a
merge closes on, which the premature-close gate must see (review p3-r4)."""
_CODE_SPAN = re.compile(r"(`+).+?\1")
_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]*)[^)]*\)")
# A fence may sit inside a blockquote or a list item (CommonMark).
_QUOTE = re.compile(r" {0,3}> ?")
_LIST_ITEM = re.compile(r" {0,3}(?:[-*+]|[0-9]{1,9}[.)])(?: {1,4}(?! )| |$)")
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)$")
_HEADING_OR_RULE = re.compile(r" {0,3}(?:#{1,6}(?: |$)|(?:\* *){3,}$|(?:- *){3,}$|(?:_ *){3,}$)")
_RENDER_MARKER = "<!-- rendered by fr for run "
FR_MARKER_PREFIXES = ("<!-- fr-", "<!-- fr:", _RENDER_MARKER)
"""How every fr marker comment begins (`<!-- fr-technical-debt -->`, `<!-- fr:gate-pass`,
the render's own stamp): under `forge.pr_body: minimal` the live PR carries none (R10)."""


def durable_pr_body_path(repo_root: Path, run_id: str) -> Path:
    """Where the full PR body render is kept when the live PR stays minimal
    (`forge.pr_body`): beside the cursor, and archived with it (R10)."""
    from fr.artifacts.layout import layout_for

    return layout_for(repo_root).path("pr-body", run_id)


def fr_markers(body: str) -> list[str]:
    """The lines of *body* that carry an fr marker, stripped, in order."""
    lines = body.splitlines()
    return [line.strip() for line in lines if any(p in line for p in FR_MARKER_PREFIXES)]


_HEADING_LINE = re.compile(r"^#{1,6}\s")
_BOLD_LEAD = re.compile(r"^\s*\*\*([^*]+)\*\*")


def _rendered_headings() -> frozenset[str]:
    """Every heading fr renders into a PR body, from fr's own constants (R4)."""
    from fr.run.historical import HISTORICAL_HEADING

    return frozenset(
        (
            *REQUIRED_SECTIONS,
            HEADING_KNOWN_DEFECTS,
            HEADING_REVIEW_LENSES,
            HEADING_OWED_DISCHARGED,
            HISTORICAL_HEADING,
            HEADING_TESTS,
        )
    )


def handwritten_after_merge(body: str, *, minimal: bool) -> list[str]:
    """The lines of a live PR body that open a hand-written after-merge section (spec
    2026-12-01-post-merge-steps R4): a Markdown heading, or a line led by a bold label,
    whose text names an after-merge step (`fr.ops.prose.PR_BODY_STEP_WORDS`). fr's own
    rendered headings are allowed; fenced text is not searched; under `forge.pr_body:
    full` only the part above fr's render marker is, under `minimal` the whole body."""
    from fr.ops.prose import PR_BODY_STEP_WORDS, names_step

    allowed = _rendered_headings()
    found: list[str] = []
    for item in _prose_lines(body, as_github=minimal):
        if item is None:
            continue
        line = item[0].strip()
        if line in allowed:
            continue
        bold = _BOLD_LEAD.match(line)
        text = line if _HEADING_LINE.match(line) else (bold.group(1) if bold else None)
        if text is not None and names_step(text, PR_BODY_STEP_WORDS):
            found.append(line)
    return found


def _one_ref_per_link(match: re.Match[str]) -> str:
    text, url = match.group(1), match.group(2)
    return text if _ISSUE_REF.search(text) else url


def _prose_lines(body: str, *, as_github: bool = False) -> Iterator[tuple[str, str] | None]:
    """`(raw line, cleaned line)` for every line of `body` outside code, and
    `None` for every line inside or opening/closing a fence — so a reader of
    neighbouring lines (`shared_closing_keywords`) never joins across one.
    Code (fenced or inline) is skipped, as GitHub skips it, and so is fr's own
    render below its marker: a finding line carries a free-text title, a state
    word (`fixed`) and `→ #N`, none of which closes.

    `as_github` reads the body as a merge does (review p3-r4): the WHOLE of it —
    a finding title below the marker reading `Fixes #959` closes #959 on merge
    all the same."""
    fence: str | None = None  # the open fence's run, e.g. "````"
    # A fence ends implicitly with its enclosing quote or list item. Remember
    # list indentation even when the opener is on a continuation line.
    containers: list[int] = []  # 0 = quote; positive = required list indentation
    can_indent = True
    scanned = body if as_github else body.split(_RENDER_MARKER, 1)[0]
    for raw in scanned.splitlines():
        line = raw.expandtabs(4)
        pos = 0
        for depth, width in enumerate(containers):
            if width:
                if line.startswith(" " * width, pos):
                    pos += width
                    continue
                if not line[pos:].strip():
                    pos = len(line)
                    continue
            elif quote := _QUOTE.match(line, pos):
                pos = quote.end()
                continue
            # A lazy continuation of an open paragraph need not repeat the
            # list indent. Keep its containers for later blocks in the item,
            # but let an interrupting block start outside them.
            if (
                width
                and not can_indent
                and not _QUOTE.match(line, pos)
                and not _LIST_ITEM.match(line, pos)
                and not _FENCE.match(line, pos)
                and not _HEADING_OR_RULE.match(line, pos)
            ):
                break
            # Reconsider the first line outside the container as fresh prose.
            del containers[depth:]
            fence = None
            can_indent = True
            break
        if fence is None:
            while marker := _QUOTE.match(line, pos) or _LIST_ITEM.match(line, pos):
                containers.append(0 if marker.re is _QUOTE else marker.end() - pos)
                pos = marker.end()
                can_indent = True
        m = _FENCE.match(line, pos)
        if fence is not None:
            if m and m[1][0] == fence[0] and len(m[1]) >= len(fence) and not m[2].strip():
                fence = None
            yield None
            continue
        if m and not (m[1][0] == "`" and "`" in m[2]):
            fence = m[1]
            can_indent = True
            yield None
            continue
        if can_indent and line.startswith("    ", pos):
            yield None
            continue
        can_indent = not line[pos:].strip()
        yield raw, _LINK.sub(_one_ref_per_link, _CODE_SPAN.sub("", raw)).replace("*", "")


def leaves_fence_open(text: str) -> bool:
    """True when *text*, read as `_prose_lines` reads a PR body, ends inside a fence:
    a block placed verbatim above more of the body would then hide the rest from
    the closing-keyword gate (`fr.shape`, lens l-security-r1)."""
    sentinel = "\n\nfr-fence-sentinel"
    return list(_prose_lines(text + sentinel, as_github=True))[-1] is None


def _closing_lines(
    body: str, *, as_github: bool = False, keyword: re.Pattern[str] = _KEYWORD
) -> Iterator[tuple[str, str, list[re.Match[str]], list[re.Match[str]]]]:
    """`(raw line, cleaned line, keyword matches, reference matches)` for every
    line of `body` that carries both a closing keyword and an issue reference,
    read as `_prose_lines` reads it. `as_github` also counts `GH-<n>`."""
    pattern = _ISSUE_REF_GITHUB if as_github else _ISSUE_REF
    for prose in _prose_lines(body, as_github=as_github):
        if prose is None:
            continue
        raw, line = prose
        keywords = list(keyword.finditer(line))
        refs = list(pattern.finditer(line))
        if keywords and refs:
            yield raw, line, keywords, refs


def closing_refs(body: str, *, as_github: bool = False) -> list[tuple[str, str, str]]:
    """`(line, keyword, ref)` for every issue reference immediately following
    a closing keyword in `body` — the keyword as written, and the
    reference as written (`#n`, `owner/repo#n` or an issue URL). The same
    code-fence, inline-code and fr-marker skipping as `shared_closing_keywords`
    — unless `as_github`, which reads the whole body and `GH-<n>` too
    (`_closing_lines`)."""
    out: list[tuple[str, str, str]] = []
    for raw, line, _keywords, refs in _closing_lines(body, as_github=as_github):
        start = 0
        for r in refs:
            if keyword := _KEYWORD_BEFORE.search(line, start, r.start()):
                out.append((raw.strip(), keyword.group(1), r.group(0)))
            start = r.end()
    return out


_REFS_KEYWORD = re.compile(r"\brefs\b", re.IGNORECASE)
"""`Refs`, case-insensitive and plural only: the bare prose word "ref" is not it."""


def referenced_refs(body: str) -> list[str]:
    """Every issue reference written on a `Refs` line of `body`, as written —
    the mention that does NOT close (spec 2026-10-06-verification-strategies §D).
    Read as `closing_refs` reads by default: code (fenced or inline) is skipped,
    and so is fr's own render below its marker, so a finding title there cannot
    fake a `Refs`. Only `#n`, `owner/repo#n` and issue URLs count, not `GH-<n>`."""
    return [
        r.group(0)
        for _raw, _line, _keywords, refs in _closing_lines(
            body, as_github=False, keyword=_REFS_KEYWORD
        )
        for r in refs
    ]


_LIST_GLUE = re.compile(r"(?:[\s,&]|\band\b|\bor\b)*", re.IGNORECASE)
"""What may sit between two references of one list: whitespace, `,`, `&`, `and`, `or`."""


def _continues(line: str, following: str) -> bool:
    """Whether `following` carries on the reference list that ends `line`: a
    closing line whose last reference is followed only by list glue, and a next
    line that opens, after glue, on a reference. Verified live on PR #1032:
    GitHub links nothing across a break, so a keyword split from its FIRST
    reference closes nothing and is left to its own line (`Closes\\n#5` shares
    nothing); only the tail of a list that already closed its first reference
    is a reference GitHub leaves open."""
    refs = list(_ISSUE_REF_GITHUB.finditer(line))
    if not (refs and _KEYWORD.search(line) and _LIST_GLUE.fullmatch(line, refs[-1].end())):
        return False
    glue = _LIST_GLUE.match(following)
    return glue is not None and _ISSUE_REF_GITHUB.match(following, glue.end()) is not None


def _wrapped_lines(body: str) -> Iterator[tuple[str, str]]:
    """`(raw, cleaned)` for every prose line of `body` (`_prose_lines`), with the
    lines a reference list wraps onto joined to the line it started on. A fence,
    a blank line, a list item or any line that does not open on a reference ends
    the list, and nothing joins across code."""
    held: tuple[str, str] | None = None
    for prose in _prose_lines(body):
        if prose is not None and held is not None and _continues(held[1], prose[1]):
            held = (f"{held[0].strip()}\n{prose[0].strip()}", f"{held[1]} {prose[1]}")
            continue
        if held is not None:
            yield held
        held = prose
    if held is not None:
        yield held


def shared_closing_keywords(body: str) -> list[tuple[str, list[str]]]:
    """Every line of `body` that shares one closing keyword across several
    issue references (gh#821), with the lines that would close each of them.

    `Closes #a and #b` closes only `#a` on GitHub, so the rule is strict: on a
    line that closes something, every reference needs its own keyword directly
    before it. A line whose keywords close nothing — no reference directly after
    any of them, as in `fix colour #123` — is prose, and shares nothing (gh#868).

    A reference list that wraps onto the next line is read as one line (gh#869,
    `_wrapped_lines`): GitHub closes only `#a` for `Closes #a,\\n#b`. References
    are read as a merge reads them, `GH-<n>` included (review r1): `Closes GH-1
    and #2` closes only GH-1.
    """
    out: list[tuple[str, list[str]]] = []
    for raw, line in _wrapped_lines(body):
        keywords = list(_KEYWORD.finditer(line))
        refs = list(_ISSUE_REF_GITHUB.finditer(line))
        if not (keywords and refs):
            continue
        starts = [0, *(r.end() for r in refs[:-1])]
        closes = [bool(_KEYWORD_BEFORE.search(line[s : r.start()])) for s, r in zip(starts, refs)]
        if all(closes) or not any(closes):
            continue
        fixed = []
        for r in refs:
            before = [k for k in keywords if k.end() <= r.start()]
            fixed.append(f"{(before[-1] if before else keywords[0]).group(1)} {r.group(0)}")
        out.append((raw.strip(), fixed))
    return out


_URL_REF = re.compile(r"^https?://(?P<host>[^/\s]+)/(?P<path>.+?)(?:/-)?/issues/(?P<n>\d+)$")


def normalize_issue_ref(
    ref: str, identity: tuple[str, str], *, host: str | None = None
) -> str | None:
    """`owner/repo#n` for a reference as a PR body writes it — a bare `#n` or
    `GH-n` takes `identity` (`(org, repo)`, no forge call), an `owner/repo#n` is
    kept, and a GitHub or GitLab issue URL (`.../issues/n`, `.../-/issues/n`)
    becomes the same shape. Owner and repo are lowercased: GitHub matches them
    case-insensitively, so `Derio-Net/Super-FR#9` is `derio-net/super-fr#9`
    (review p3-r4). `None` for anything else.

    With *host* (the forge's hostname), a URL counts only on that host, compared
    case-insensitively; `""` (the host is unknown) counts no URL. The path alone
    cannot tell this repo's issue from a lookalike on another host, which a merge
    never closes (super-fr#1488). Without *host*, any host is read."""
    here = f"{identity[0]}/{identity[1]}".lower()
    if ref.startswith("#"):
        return f"{here}{ref}"
    gh = re.fullmatch(r"(?i:gh)-(\d+)", ref)
    if gh:
        return f"{here}#{gh.group(1)}"
    url = _URL_REF.match(ref)
    if url and host is not None and url.group("host").lower() != host.lower():
        return None
    if url:
        return f"{url.group('path').lower()}#{url.group('n')}"
    if re.fullmatch(r"[\w.-]+/[\w.-]+#\d+", ref):
        repo, _, n = ref.partition("#")
        return f"{repo.lower()}#{n}"
    return None


def issue_refs(text: str, identity: tuple[str, str]) -> set[str]:
    """Every issue reference in `text`, as `normalize_issue_ref` spells it —
    extracted with the PR-body parser's own regex, so `#1` is never read out of
    `#12` and a bare `#n` is `identity`'s (spec 2026-10-14 R12, review p3-r2)."""
    found: set[str] = set()
    for match in _ISSUE_REF_GITHUB.finditer(text):
        ref = normalize_issue_ref(match.group(0), identity)
        if ref is not None:
            found.add(ref)
    return found


@dataclass(frozen=True)
class PrematureClose:
    """A closing line whose issue is still held open (R15; exit-gates R11): by a
    row — post-merge and not walk-verified, or gated by a post-merge gate — or by
    a narrowing decision the operator did not answer."""

    line: str
    ref: str
    rows: tuple[str, ...]
    decisions: tuple[str, ...] = ()
    tracks: tuple[str, ...] = ()
    """Owed rows whose `issues:` names it — the issue tracks their rest (p3-r5)."""

    @property
    def fix(self) -> str:
        return f"Refs {self.ref}"


def premature_closes(
    live_body: str,
    matrix: Matrix,
    identity: tuple[str, str],
    holds_open: Callable[[Row], bool],
    *,
    exit: Exit | None = None,
    narrowings: Sequence[JournalEntry] = (),
) -> list[PrematureClose]:
    """Each closing-keyword line of `live_body` whose issue is held open:

    - a row of `matrix` cites it while `holds_open(row)` — it is post-merge and
      not walk-verified (spec §D, R15) — or while `exit` gates the row with a
      post-merge gate (exit-gates R11), whatever its strategy, until a walk
      verifies it (a walked row is how its gate passes, R14);
    - a narrowing decision in `narrowings` names it and does not carry
      `decided_by=operator` (R11, R12);
    - it is the `issues:` ref of an owed row (`OWED_ROW_STATUSES`): the issue
      tracks what the row still owes (review p3-r5).

    Merging such a PR would close an issue its promise has not been verified
    for; `Refs <ref>` mentions it without closing."""
    holding, narrowed, tracking = _held_sets(
        matrix, identity, holds_open, exit=exit, narrowings=narrowings
    )
    out: list[PrematureClose] = []
    for line, _keyword, written in closing_refs(live_body, as_github=True):
        ref = normalize_issue_ref(written, identity)
        if ref is not None and (ref in holding or ref in narrowed or ref in tracking):
            out.append(
                PrematureClose(
                    line,
                    ref,
                    tuple(holding.get(ref, ())),
                    tuple(narrowed.get(ref, ())),
                    tuple(tracking.get(ref, ())),
                )
            )
    return out


def _held_sets(
    matrix: Matrix,
    identity: tuple[str, str],
    holds_open: Callable[[Row], bool],
    *,
    exit: Exit | None,
    narrowings: Sequence[JournalEntry],
) -> tuple[dict[str, list[str]], dict[str, list[str]], dict[str, list[str]]]:
    """`(holding, narrowed, tracking)`: issue ref (`normalize_issue_ref`'s
    spelling) -> the rows, decisions and owed rows that hold it open — the one
    reading `premature_closes` and `held_issues` share."""
    from fr.acceptance.walks import walk_verified
    from fr.verification.exit import is_post_merge_gate

    def gated(row: Row) -> bool:
        return (
            exit is not None
            and is_post_merge_gate(exit.row_gates.get(row.id, "none"))
            and not walk_verified(row)
        )

    def key(issue: str) -> str:
        return normalize_issue_ref(issue, identity) or issue.lower()

    holding: dict[str, list[str]] = {}
    tracking: dict[str, list[str]] = {}
    for row in matrix.rows:
        for issue in row.issues:
            if holds_open(row) or gated(row):
                holding.setdefault(key(issue), []).append(row.id)
            elif row.status in OWED_ROW_STATUSES:
                tracking.setdefault(key(issue), []).append(row.id)
    narrowed: dict[str, list[str]] = {}
    for decision in narrowings:
        if decision.decided_by == "operator":
            continue
        for issue in decision.narrows:
            narrowed.setdefault(key(issue), []).append(decision.id)
    return holding, narrowed, tracking


def held_issues(
    matrix: Matrix,
    identity: tuple[str, str],
    holds_open: Callable[[Row], bool],
    *,
    exit: Exit | None = None,
    narrowings: Sequence[JournalEntry] = (),
) -> dict[str, str]:
    """Issue ref -> why `premature_closes` would refuse a closing line for it
    (owed-archive R5): a discharged owed issue held here is rendered `Refs`.
    Every row and decision id is quoted in a code span (review p2-r1): the
    closing-keyword parser skips code, so an id such as `owed-close-at-merge`
    never turns fr's own `Refs` line into a close."""
    holding, narrowed, tracking = _held_sets(
        matrix, identity, holds_open, exit=exit, narrowings=narrowings
    )
    out: dict[str, str] = {}
    for ref in sorted({*holding, *narrowed, *tracking}):
        why: list[str] = []
        if ref in holding:
            why.append(f"row {_code_ids(holding[ref])} still holds it open")
        if ref in narrowed:
            why.append(f"decision {_code_ids(narrowed[ref])} narrows it, unanswered")
        if ref in tracking:
            why.append(f"owed row {_code_ids(tracking[ref])} tracks its rest")
        out[ref] = " and ".join(why)
    return out


def _code_ids(ids: Iterable[str]) -> str:
    """Each id as one inline code span, its own backticks and line breaks replaced
    so the span cannot end early."""
    spans = (" ".join(i.replace("`", "'").split()) for i in ids)
    return ", ".join(f"`{span}`" for span in spans)


# --- owed actions discharged (owed-archive-side-effects R4-R6, R15) ---------------

HEADING_OWED_DISCHARGED = "## Owed actions discharged"

OWED_NOT_APPLICABLE = (
    "Not applicable: under this placement fr's journals live outside the checkout, so "
    "`fr journal resolve` closed each discharged owed issue at once."
)
"""The section's body under quiet and stealth (R15): never "None.", which would read
as a check that ran."""


class UnreadableDischargeError(Exception):
    """What the branch discharged cannot be told (review p2-r2): an input the R4
    reading needs could not be read. `deliver` refuses, naming it."""


@dataclass(frozen=True)
class DischargedOwed:
    """An owed entry the branch discharged whose filed issue is in this repo:
    merging the branch closes `ref` (`owner/repo#n`)."""

    ref: str
    entry: str


def _journal_at(repo_root: Path, rev: str, rel: str) -> list[JournalEntry] | None:
    """The journal at `rev:rel`, parsed, or None when it is not there. Raises
    `UnreadableDischargeError` when it is there and does not parse."""
    from fr.git import git_answer

    shown = git_answer(repo_root, "show", f"{rev}:{rel}")
    if shown.returncode != 0:
        return None
    try:
        return parse_journal(shown.stdout)
    except JournalParseError as e:
        raise UnreadableDischargeError(f"the journal {rel} at {rev} does not parse ({e})") from e


def _fixed_owed(entries: list[JournalEntry]) -> set[str]:
    states = effective_finding_states(entries)
    return {
        e.id
        for e in entries
        if e.kind == "owed" and e.resolves is None and states.get(e.id) == "fixed"
    }


def _fixed_filed(entries: list[JournalEntry]) -> set[str]:
    """The fixed owed ids of `entries` that carry a `filed_as`."""
    from fr.journal.model import owed_filed_as

    return _fixed_owed(entries) & set(owed_filed_as(entries))


def discharged_owed(repo_root: Path) -> list[DischargedOwed]:
    """Every owed entry the branch discharged (R4): in a spec, plan or debug
    journal, live or archived, that `merge-base(HEAD, <default ref>)..HEAD`
    changed, whose effective state is `fixed` at HEAD and not in that journal at
    the default ref (read at either its live or its archived path, so a journal
    archived on the branch compares with its live copy) — and whose `filed_as`
    names an issue in THIS repo (`fr.owed_refs.own_issue`, the reading resolve
    closes by).

    Empty under quiet and stealth (R15: `discharge_travels` is false, resolve
    closed the issue at once), and when no journal at HEAD holds a fixed owed
    entry with a filed issue (nothing could have been discharged). Otherwise an
    input that cannot be read — the default ref, the merge-base, the diff, a
    changed journal, the repo's owed identity — raises `UnreadableDischargeError`
    naming it (review p2-r2), never an empty answer."""
    from fr.archive_followups import owed_identity
    from fr.git import GitUnavailableError
    from fr.journal.model import owed_issues
    from fr.owed_refs import discharge_travels, own_issue

    if not discharge_travels(repo_root):
        return []
    try:
        if not _any_fixed_filed_at_head(repo_root):
            return []
        default, rels = _changed_journals(repo_root)
        found: list[tuple[str, str]] = []
        for rel in rels:
            entries = _journal_at(repo_root, "HEAD", rel)
            if entries is None:
                raise UnreadableDischargeError(f"the changed journal {rel} cannot be read at HEAD")
            fixed = _fixed_filed(entries) - _fixed_at_default(repo_root, default, rel)
            issues = owed_issues(entries)
            found += [(e.id, ref) for e in entries if e.id in fixed for ref in issues[e.id]]
    except GitUnavailableError as e:
        raise UnreadableDischargeError(f"git could not be run ({e})") from e
    if not found:
        return []
    own, why = owed_identity(repo_root)
    if own is None:
        raise UnreadableDischargeError(f"the repo's owed identity cannot be read ({why})")
    out: list[DischargedOwed] = []
    seen: set[str] = set()
    for eid, ref in found:
        target = own_issue(repo_root, ref, own)
        if isinstance(target, tuple) and f"{target[0]}#{target[1]}".lower() not in seen:
            seen.add(f"{target[0]}#{target[1]}".lower())
            out.append(DischargedOwed(ref=f"{target[0]}#{target[1]}", entry=eid))
    return out


def _journal_dirs() -> tuple[str, str]:
    from fr.journal.model import IMPLEMENTED_JOURNALS_REL, JOURNALS_REL

    return JOURNALS_REL.as_posix(), IMPLEMENTED_JOURNALS_REL.as_posix()


def _any_fixed_filed_at_head(repo_root: Path) -> bool:
    """Whether any journal at HEAD holds a fixed owed entry with a filed issue —
    the only state in which the branch can have discharged one."""
    from fr.git import git_answer

    listed = git_answer(
        repo_root, "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", *_journal_dirs()
    )
    if listed.returncode != 0:
        raise UnreadableDischargeError(
            f"HEAD's journals cannot be listed ({listed.stderr.strip() or 'git ls-tree failed'})"
        )
    for rel in (p for p in listed.stdout.split("\0") if p.endswith(".md")):
        if _fixed_filed(_journal_at(repo_root, "HEAD", rel) or []):
            return True
    return False


def _changed_journals(repo_root: Path) -> tuple[str, list[str]]:
    """`(default ref, journal paths)` the branch added or modified since its
    merge-base with the default ref. Raises `UnreadableDischargeError` when the
    default ref, the merge-base or the diff cannot be read."""
    from fr.git import git_answer, remote_default_ref
    from fr.proportionality import feature_merge_base

    default = remote_default_ref(repo_root)
    if not isinstance(default, str):
        why = "no remote or no default branch" if default is None else str(default)
        raise UnreadableDischargeError(f"the default ref cannot be read ({why})")
    base = feature_merge_base(repo_root, default)
    if base is None:
        raise UnreadableDischargeError(f"HEAD has no merge-base with {default}")
    diff = git_answer(
        repo_root,
        *("diff", "-z", "--no-renames", "--name-only", "--diff-filter=AM", base, "HEAD"),
        *("--", *_journal_dirs()),
    )
    if diff.returncode != 0:
        raise UnreadableDischargeError(
            f"the journal diff against {default} cannot be read "
            f"({diff.stderr.strip() or 'git diff failed'})"
        )
    return default, [p for p in diff.stdout.split("\0") if p.endswith(".md")]


def _fixed_at_default(repo_root: Path, default: str, rel: str) -> set[str]:
    """The owed ids already fixed in this journal at the default ref, read at its
    live and its archived path (a journal archived on the branch was live there),
    each also below the old artifact root (spec 2026-12-09-quiet-cutover R48: a branch
    that renames the root moves every journal, and the default ref still holds it there)."""
    from fr.artifacts.paths import to_old_root
    from fr.journal.model import IMPLEMENTED_JOURNALS_REL, JOURNALS_REL

    path = Path(rel)
    top = (
        IMPLEMENTED_JOURNALS_REL if path.is_relative_to(IMPLEMENTED_JOURNALS_REL) else JOURNALS_REL
    )
    tail = path.relative_to(top)
    fixed: set[str] = set()
    for where in (JOURNALS_REL, IMPLEMENTED_JOURNALS_REL):
        now = (where / tail).as_posix()
        for spelled in dict.fromkeys((now, to_old_root(now))):
            if spelled is not None:
                fixed |= _fixed_owed(_journal_at(repo_root, default, spelled) or [])
    return fixed


def render_owed_discharged(items: Sequence[DischargedOwed], held: Mapping[str, str]) -> str:
    """The `## Owed actions discharged` body: `Closes <ref>` per item, `Refs <ref>
    — held: <reason>` for one `held` names (R5, keyed by `normalize_issue_ref`'s
    lowercase spelling; `held_issues` quotes its ids so the line never reads as a
    close), or "None."."""
    lines = []
    for item in items:
        why = held.get(item.ref.lower())
        lines.append(f"Refs {item.ref} — held: {why}" if why else f"Closes {item.ref}")
    return "\n".join(lines) if lines else "None."


def run_held_issues(repo_root: Path, state: RunState) -> dict[str, str]:
    """`held_issues` over the run's effective matrix, exit and narrowing decisions
    — the inputs `deliver`'s premature-close gate reads. Raises what they raise
    (`AcceptanceError`, `UnreadableJournalError`)."""
    from fr.acceptance.check import resolve_identity
    from fr.acceptance.fold import has_fragments, load_effective
    from fr.requirements import load_spec_matrix, run_spec
    from fr.verification.exit import run_exit

    narrowings = run_narrowings(repo_root, state)
    matrix = load_effective(repo_root)
    if not any(row.issues for row in matrix.rows) and not narrowings:
        return {}
    identity = resolve_identity(matrix, repo_root)
    spec_rel = run_spec(state)
    spec_ref = (
        load_spec_matrix(repo_root, spec_rel)[1]
        if spec_rel is not None and has_fragments(repo_root)
        else None
    )
    try:
        exit_ = run_exit(repo_root, state)
    except Exception:  # noqa: BLE001 — as the premature-close gate reads it
        exit_ = None
    return held_issues(
        matrix,
        identity,
        holds_open_for_run(repo_root, state, matrix, spec_ref),
        exit=exit_,
        narrowings=narrowings,
    )


_STEALTH_UNKNOWN = "Unknown: a recorded input could not be read."
"""What the public body says under stealth, which names none of fr's files."""


class _JournalUnreadError(UnreadableDischargeError):
    """A feature journal that cannot be read: its path and the error, kept apart so that
    only a sanitised reason reaches the body (sec-sanitise-pr-body-errors)."""

    def __init__(self, path: Path, error: BaseException) -> None:
        super().__init__(f"{path} cannot be read: {error}")
        self.path = path
        self.error = error


def _public_reason(repo_root: Path, error: BaseException) -> str:
    """What the public body may say about *error*: an OSError's own words (`strerror`),
    never its message, which carries the absolute path; a Test Plan heading's message,
    which names the spec repo-relative; otherwise the error's class."""
    from fr.spec import TestPlanHeadingError

    if isinstance(error, OSError):
        return error.strerror or type(error).__name__
    if isinstance(error, TestPlanHeadingError):
        return public_text(repo_root, str(error))
    return type(error).__name__


def public_text(repo_root: Path, text: str) -> str:
    """*text* fit for a public body: credentials, token-shaped strings and home paths
    redacted (`fr.debt.render.redact`), and the checkout's absolute path dropped."""
    from fr.debt.render import redact

    return redact(text.replace(f"{Path(repo_root)}/", "").replace(str(Path(repo_root)), "."))


def unknown_line(repo_root: Path, public: str, detail: str) -> str:
    """One PR-body line built from something fr could not read (sec-sanitise-pr-body-errors):
    the full *detail* goes to the operator on stderr, the body gets `Unknown: <public>`
    made safe by `public_text`, or under stealth one generic line that names no fr file."""
    import sys

    from fr.artifacts.paths import STEALTH, outside_repo

    sys.stderr.write(f"fr: PR body: {detail}\n")
    if outside_repo(repo_root) == STEALTH:
        return _STEALTH_UNKNOWN
    return f"Unknown: {public_text(repo_root, public)}."


def unread_line(
    repo_root: Path, what: str, rel: str, error: BaseException, path: Path | None = None
) -> str:
    """`unknown_line` for one file that could not be read: *what* and its repo-relative
    *rel* (or its bare name, for a file outside the checkout) and `_public_reason`."""
    detail = f"{what} {path or rel} could not be read: {error}"
    shown = place_of(repo_root, rel) if not Path(rel).is_absolute() else Path(rel).name
    return unknown_line(
        repo_root, f"{what} `{shown}` could not be read ({_public_reason(repo_root, error)})",
        detail,
    )  # fmt: skip


def _resolved_in_feature_root(repo_root: Path) -> list[str]:
    """Under quiet and stealth (spec 2026-12-03-metadata-off-product-branch R17): the owed
    entries the feature's own journals hold fixed with an issue of this repo.
    Resolution does not prove the forge closed the issue.
    Empty when none. `UnreadableDischargeError` when a journal, or the repo's owed
    identity that a settled entry needs, cannot be read: never "not applicable"
    (l-errors-r5)."""
    from fr.archive_followups import owed_identity
    from fr.artifacts.layout import layout_for
    from fr.journal.model import journal_files, owed_issues
    from fr.owed_refs import own_issue

    own: str | None = None
    layout = layout_for(repo_root, read_only=True)
    if layout.own is None:
        return []
    names = {
        "spec": [layout.own],
        "plan": sorted(layout.held("plan")),
        "debug": sorted(layout.held("journal-debug")),
    }
    found: list[str] = []
    seen: set[str] = set()
    for scope, slugs in names.items():
        files = (f for slug in slugs for f in journal_files(repo_root, scope, slug))  # type: ignore[arg-type]
        for path in (f for f in files if f.exists()):
            try:
                entries = parse_journal(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, JournalParseError) as e:
                raise _JournalUnreadError(path, e) from e
            issues = owed_issues(entries)
            settled = sorted(_fixed_filed(entries))
            if settled and own is None:
                own, why = owed_identity(repo_root)
                if own is None:
                    raise UnreadableDischargeError(f"whose issues these are cannot be told: {why}")
            for eid, ref in ((eid, ref) for eid in settled for ref in issues[eid]):
                assert own is not None
                target = own_issue(repo_root, ref, own)
                key = f"{target[0]}#{target[1]}" if isinstance(target, tuple) else ""
                if key and key.lower() not in seen:
                    seen.add(key.lower())
                    found.append(f"Refs {key} — journal entry {eid} resolved before merge")
    return found


class ClosureChecks:
    """One child-list decision per issue for one render and its live-body gates."""

    def __init__(self) -> None:
        self.verdicts: dict[QualifiedIssue, CloseVerdict] = {}

    def check(self, client: GhClient, issue: QualifiedIssue) -> CloseVerdict:
        from fr.ghclient import live_close_verdict

        if issue not in self.verdicts:
            self.verdicts[issue] = live_close_verdict(client, issue)
        return self.verdicts[issue]


def owed_holds(
    repo_root: Path,
    state: RunState,
    items: Sequence[DischargedOwed],
    checks: ClosureChecks,
) -> dict[str, str]:
    """The renderer and live-body requirement must agree on every non-closing line."""
    from fr.hostclient import client_for
    from fr.issue_relations import QualifiedIssue
    from fr.settings import forge_allows

    held = dict(run_held_issues(repo_root, state))
    permitted = forge_allows(repo_root, "issues", lenient=True)
    client = None
    for item in items:
        key = item.ref.lower()
        if key in held:
            continue
        if not permitted:
            held[key] = "issue writes disabled"
            continue
        if client is None:
            client = client_for(repo_root)
        verdict = checks.check(client, QualifiedIssue.parse(key))
        if not verdict.allowed:
            # Don't publish child identities or an adapter error to the PR.
            held[key] = (
                "open or unreadable child issues" if verdict.has_children else "child check failed"
            )
    return held


def _owed_discharged(repo_root: Path, state: RunState, checks: ClosureChecks | None = None) -> str:
    """The section's body: "Not applicable" under quiet and stealth (R15), what
    could not be read (deliver refuses it, p2-r2), else the listing."""
    from fr.acceptance.model import AcceptanceError
    from fr.owed_refs import discharge_travels

    if not discharge_travels(repo_root):
        try:
            resolved = _resolved_in_feature_root(repo_root)
        except _JournalUnreadError as e:
            return unread_line(repo_root, "this feature's journal", e.path.name, e.error, e.path)
        except UnreadableDischargeError as e:
            return unknown_line(
                repo_root, f"fr could not tell what this feature's journals settled — {e}", str(e)
            )
        return "\n".join(resolved) if resolved else OWED_NOT_APPLICABLE
    try:
        items = discharged_owed(repo_root)
    except UnreadableDischargeError as e:
        return unknown_line(
            repo_root, f"fr could not tell what this branch discharged — {e}", str(e)
        )
    if not items:
        return "None."
    try:
        held = owed_holds(repo_root, state, items, checks or ClosureChecks())
    except AcceptanceError, UnreadableJournalError:  # deliver's own gate refuses these
        held = {item.ref.lower(): "cannot establish closure eligibility" for item in items}
    return render_owed_discharged(items, held)


# --- leftovers (exit-gates R9) ---------------------------------------------------

OWED_ROW_STATUSES = ("not-implemented", "unwired", "walk-owed")
"""The statuses that make a row citing the run's spec an owed row (R9)."""


@dataclass(frozen=True)
class Leftover:
    """One thing a run leaves behind that `deliver` will not ship unaccounted
    (R9): its kind, its id, a line naming it, and the command(s) that account
    for it."""

    kind: str  # finding | owed | row | narrowing
    id: str
    what: str
    fix: str

    def line(self) -> str:
        return f"{self.kind} {self.id} — {self.what}\n    fix: {self.fix}"


def run_narrowings(repo_root: Path, state: RunState) -> list[JournalEntry]:
    """Every narrowing decision of the run's spec and plan journals (R12)."""
    from fr.journal.file import narrowing_decisions

    return [
        d
        for _s, _slug, entries in _journals(repo_root, state, strict=True)
        for d in narrowing_decisions(entries)
    ]


def _has_tracker(repo_root: Path) -> bool:
    """`False` only when fr files no issue here (`forge.issues` or `forge.labels`
    off — a filed issue carries its labels — or `tracking: none`): `fr journal file`
    would refuse, so the leftover stays recorded. An unreadable services declaration
    counts as a tracker (fail closed: more is asked, not less). An unreadable settings
    file refuses."""
    from fr.settings import forge_allows

    return all(forge_allows(repo_root, k, lenient=True) for k in ("issues", "labels"))


def _forge_lists_issues(repo_root: Path) -> bool:
    """Whether the repo's forge adapter can list issues, which owed reuse by label needs
    (R13): the adapter's own declaration (`declares_unsupported`), the same `list_issues`
    whose `UnsupportedForgeOperation` makes `fr archive` and `fr journal file` keep an owed
    action in the journal. Builds the client and calls nothing on the forge."""
    from fr.ghclient import declares_unsupported
    from fr.hostclient import client_for

    return not declares_unsupported(client_for(repo_root), "list_issues")


def _feature_flag(repo_root: Path, row_id: str, state: RunState) -> str:
    """`--feature <the run's spec slug>`: a leftover's link may run after the merge, with
    no run on the branch, and R16 writes it to this feature's fragment."""
    from fr.acceptance.amend import feature_flag
    from fr.requirements import run_spec

    return feature_flag(repo_root, row_id, spec=run_spec(state))


def unaccounted(repo_root: Path, state: RunState, exit: Exit | None) -> list[Leftover]:
    """R9's unaccounted leftovers, in journal then matrix order. Each kind has
    its own accounting rule:

    - an out-of-scope finding in either journal → deferred `--tracked-by`, unless the
      operator marked it at a review's limit of rounds: close-out files that one;
    - an `owed` journal entry → `filed_as`;
    - an owed row citing the spec (`OWED_ROW_STATUSES`) → gated by a post-merge
      gate of this run, or carrying `issues:`;
    - a narrowing decision → a later decision filing it (`remainder_tracked_by=`).

    Raises `UnreadableJournalError` when either journal does not parse.

    Under `forge.issues: off` (or `tracking: none`) only the gate route applies: the
    journal kinds stay recorded in the journal and the PR body, and a row's only fix is
    its gate. In a repo with no CI a row's fix offers `local` first (R6 of spec
    2026-11-14-acceptance-local-status).
    `exit` is `None` when it cannot be read; no row is then judged here (the
    label sync refuses an unreadable exit)."""
    from fr.journal.file import narrowing_accounted, narrowing_decisions
    from fr.journal.model import open_owed_ids, owed_filed_as
    from fr.verification.exit import is_post_merge_gate

    tracker = _has_tracker(repo_root)
    owed_fileable = tracker and _forge_lists_issues(repo_root)  # R13: else it stays recorded
    no_ci: bool | None = None  # asked once, and only when a row is owed
    out: list[Leftover] = []
    if tracker:
        for scope, slug, entries in _journals(repo_root, state, strict=True):

            def file(eid: str, scope: str = scope, slug: str = slug) -> str:
                return f"fr journal file --scope {scope} --slug {slug} --id {eid}"

            states = effective_finding_states(entries)
            # A leftover is fixed or answered, never filed (spec 2026-12-01 R4): the
            # leftover gate asks for it, so this one does not. A finding that came back is
            # filed as its newest (`superseded`).
            leftovers = {*leftover_ids(entries), *known_open_defects(entries), *superseded(entries)}
            for e in entries:
                if (
                    e.kind == "finding"
                    and e.resolves is None
                    and states.get(e.id) == "out-of-scope"
                    and e.id not in leftovers
                ):
                    out.append(Leftover("finding", e.id, f"out of scope: {e.title}", file(e.id)))
            filed = owed_filed_as(entries)
            for oid in open_owed_ids(entries) if owed_fileable else ():
                if oid not in filed:
                    title = next(e.title for e in entries if e.id == oid)
                    out.append(Leftover("owed", oid, f"owed, not filed: {title}", file(oid)))
            for d in narrowing_decisions(entries):
                if narrowing_accounted(entries, d) is None:
                    narrows = ", ".join(d.narrows)
                    out.append(Leftover("narrowing", d.id, f"narrows {narrows}", file(d.id)))
    for row in exit.rows if exit is not None else ():
        if row.status not in OWED_ROW_STATUSES:
            continue
        if exit is not None and is_post_merge_gate(exit.row_gates.get(row.id, "none")):
            continue
        if tracker and row.issues:
            continue
        gate = (
            f"fr verification set --run {state.run} --row {row.id} --gate tester "
            '--reason "<why it waits for a live walk>"'
        )
        issue = (
            f"fr acceptance set-status --id {row.id} --status {row.status} "
            '--issue <owner/repo#n> --notes "<where the rest is tracked>" '
            + _feature_flag(repo_root, row.id, state)
        )
        fix = f"{gate}  — or —  {issue}" if tracker else gate
        if no_ci is None:
            from fr.acceptance.ci import ci_known_none

            # Only where fr KNOWS there is no CI: an unreadable declaration offers no
            # `local`, which every writer would refuse (lens docs-accuracy r5).
            no_ci = ci_known_none(repo_root)
        if no_ci:
            # Spec 2026-11-14-acceptance-local-status R6: with no CI, a row a test
            # verifies is `local`, earned at this deliver; the gate stays for the rest.
            local = (
                f"fr acceptance set-status --id {row.id} --status local "
                '--level unit=<repo>:<path>#<test> --notes "<which test verifies it>" '
                + _feature_flag(repo_root, row.id, state)
            )
            fix = f"{local}  — or —  {fix}"
        out.append(Leftover("row", row.id, f"{row.status}, neither gated nor tracked", fix))
    return out


class UnreadableJournalError(Exception):
    """A journal a `deliver` gate must read does not parse (review p3-r4): the
    gate refuses, naming it, rather than judge a run with a journal dropped."""


def _journals(
    repo_root: Path, state: RunState, *, strict: bool = False
) -> list[tuple[str, str, list[JournalEntry]]]:
    """`(scope, slug, entries)` of the run's spec, plan and debug journals. A journal
    that does not parse is skipped by the render (fail open) and raises
    `UnreadableJournalError` when `strict` — what every gate passes."""
    out: list[tuple[str, str, list[JournalEntry]]] = []
    emitted: dict[str, str] = {}
    for record in state.steps.values():
        emitted.update(record.emitted or {})
    wanted: list[tuple[str, str]] = []
    if "spec" in emitted:
        wanted.append(("spec", spec_journal_slug(Path(emitted["spec"]).stem)))
    if "plan" in emitted:
        wanted.append(("plan", Path(emitted["plan"]).name))
    if "debug" in emitted:
        wanted.append(("debug", Path(emitted["debug"]).stem))
    for scope, slug in wanted:
        try:
            entries, path = read_journal(repo_root, scope, slug)  # type: ignore[arg-type]
        except JournalParseError as e:
            if strict:
                raise UnreadableJournalError(
                    f"the {scope} journal {slug} does not parse: {e}"
                ) from e
            continue
        if path is not None:
            out.append((scope, slug, entries))
    return out


def run_journals(repo_root: Path, state: RunState) -> list[tuple[str, str, list[JournalEntry]]]:
    """`(scope, slug, entries)` of every journal the run owns, strictly read: what the
    `deliver` gates judge (a journal that does not parse raises
    `UnreadableJournalError`)."""
    return _journals(repo_root, state, strict=True)


def _finding_line(scope: str, entry: JournalEntry, state: str, where: str | None) -> str:
    phase = f", phase {entry.phase}" if entry.phase is not None else ""
    tail = f" → {where}" if where else ""
    return f"- `{entry.id}` ({scope}{phase}) — {entry.title} — **{state}**{tail}"


def _findings(repo_root: Path, state: RunState) -> tuple[list[str], list[str], list[str]]:
    """The findings' lines: this change's, the out-of-scope ones, and the known open defects."""
    inside: list[str] = []
    outside: list[str] = []
    defects: list[str] = []
    for scope, _slug, entries in _journals(repo_root, state):
        states = effective_finding_states(entries)
        tracked = {e.resolves: e.tracked_by for e in entries if e.resolves and e.tracked_by}
        # A leftover is the run's own work, never out of scope (spec
        # 2026-12-01-run-leftovers-phase R4): listed among the change's findings.
        leftovers = set(leftover_ids(entries))
        known = set(known_open_defects(entries))
        gone = superseded(entries)  # a finding that came back is shown as its newest
        for e in entries:
            if e.kind != "finding" or e.resolves is not None or e.id in gone:
                continue
            if e.id in known:
                defects.append(_finding_line(scope, e, "open", "filed at close-out"))
                continue
            verdict: str = states.get(e.id, e.state or "open")
            if e.id in leftovers:
                verdict = "leftover"
            line = _finding_line(scope, e, verdict, tracked.get(e.id))
            (outside if verdict in _CLOSED_OUT else inside).append(line)
    return inside, outside, defects


def render_out_of_scope(lines: Sequence[str]) -> str:
    return "\n".join(lines) if lines else "None."


def post_merge_owed_lines(
    matrix: Matrix, spec_ref: str, verification: SpecVerification
) -> list[str]:
    """One line per row citing the spec whose EFFECTIVE strategy is post-merge
    (spec 2026-10-06-verification-strategies §B), with the section's reason or
    `no reason recorded (legacy)`. A strategy that does not resolve is listed
    with the error, never silently dropped."""
    from fr.requirements import rows_citing
    from fr.verification.model import StrategyError

    lines: list[str] = []
    for r in rows_citing(matrix, spec_ref):
        try:
            owed = verification.is_post_merge(r)
        except StrategyError as e:
            lines.append(f"- `{r.id}` — {r.acceptance} — strategy does not resolve: {e}")
            continue
        if owed:
            reason = verification.reason(r) or "no reason recorded (legacy)"
            lines.append(f"- `{r.id}` — {r.acceptance} — {reason}")
    return lines


def walk_command(run: str, strategy: str, row_id: str) -> str:
    """The exact walk an operator runs for one operator-driven row (R12)."""
    return (
        f"fr verification walk --run {run} --model <model> --strategy {strategy} "
        f"--client <client-repo> --row {row_id}"
    )


def prerelease_route(manifest: StrategyManifest, branch: str, scenario: str | None) -> str:
    """What an operator runs, from the repo root, for one row on a `source:
    prerelease` strategy — which `fr verification walk` refuses (review p3-r5).
    Cut the rc (`fr verification prerelease` prints its `<source>`), then ONE
    shell line: install it into a throwaway prefix through the repo's install
    contract (`UV_TOOL_*` inside the prefix, as the walk does, so the
    operator's own `fr` is untouched) and run the scenario in the client repo
    with the prefix first on PATH. Runs as written once `<source>` and
    `<client-repo>` are filled."""
    from fr.verification.walk import render_argv

    values = {
        "prefix": "$prefix",
        "bin": "$prefix/bin",
        "source": "<source>",
        "repo": "$repo",
        "worktree": "$repo",
        "client": "<client-repo>",
        "fixture": "<client-repo>",
        "scenario": f"$repo/{scenario or '<scenario>'}",
    }

    def shell(argv: list[str]) -> str:
        return " ".join(f'"{a}"' if "$" in a else a for a in argv)

    install = shell(render_argv(manifest.install or (), values))
    run = shell(["sh", *render_argv(manifest.scenario or ("{scenario}",), values)])
    return (
        f"`fr verification prerelease --branch {branch}` prints the rc's `<source>`; then "
        f'`repo=$(pwd) prefix=$(mktemp -d) && UV_TOOL_DIR="$prefix/uv-tools" '
        f'UV_TOOL_BIN_DIR="$prefix/bin" {install} && cd <client-repo> && '
        f'PATH="$prefix/bin:$PATH" {run}`'
    )


def pre_merge_owed_lines(
    matrix: Matrix,
    spec_ref: str,
    verification: SpecVerification,
    run: str,
    branch: str = "<branch>",
) -> list[str]:
    """One line per row citing the spec whose effective strategy is
    operator-driven and pre-merge (spec §D, R12), each with its walk command —
    or, for a `source: prerelease` strategy the walk refuses, its manual route
    (`prerelease_route`); a strategy that does not resolve is listed with the
    error, never dropped."""
    from fr.requirements import rows_citing
    from fr.verification.model import StrategyError
    from fr.verification.resolve import resolve_strategy

    lines: list[str] = []
    for r in rows_citing(matrix, spec_ref):
        name = verification.strategy(r)
        if name is None or name == "none":
            continue
        try:
            manifest = resolve_strategy(name, verification.repo_root)
        except StrategyError as e:
            lines.append(f"- `{r.id}` — {r.acceptance} — strategy does not resolve: {e}")
            continue
        if manifest.when != "pre-merge" or manifest.driver != "operator":
            continue
        if manifest.source == "prerelease":
            route = prerelease_route(manifest, branch, r.scenario)
            lines.append(f"- `{r.id}` — {r.acceptance} — {route}")
        else:
            lines.append(f"- `{r.id}` — {r.acceptance} — `{walk_command(run, name, r.id)}`")
    return lines


def _pre_merge_owed(repo_root: Path, state: RunState) -> str:
    """Every operator-driven pre-merge row citing the run's spec with its walk
    command, then the Ready-checklist line the operator ticks after the walk —
    or `None.` (spec §D, R12). `deliver` does not wait for the walk."""
    from fr.settings import disabled, disabled_because

    if disabled(repo_root, "acceptance"):
        return disabled_because("acceptance", "no acceptance rows") + "."

    from fr.acceptance.amend import feature_flag
    from fr.acceptance.fold import has_fragments
    from fr.acceptance.model import AcceptanceError
    from fr.requirements import load_spec_matrix, run_spec
    from fr.verification.rows import shape_default, spec_verification
    from fr.verification.spec_section import SectionError

    spec_rel = run_spec(state)
    if spec_rel is None or not has_fragments(repo_root):
        return "None."
    try:
        matrix, spec_ref = load_spec_matrix(repo_root, spec_rel)
        verification = spec_verification(repo_root, spec_rel, shape_default(repo_root, state))
    except (AcceptanceError, SectionError) as e:
        return _unavailable(repo_root, e)
    lines = pre_merge_owed_lines(matrix, spec_ref, verification, state.run, state.branch)
    if not lines:
        return "None."
    lines.append(
        "- [ ] Ready: the walk above is run and recorded (`fr acceptance set-status "
        "--walk <log> --harness <h> --model <m> --strategy <s> --notes ... "
        f"{feature_flag(repo_root, spec=spec_rel)}`)"
    )
    return "\n".join(lines)


def holds_open_for_run(
    repo_root: Path, state: RunState, matrix: Matrix, spec_ref: str | None
) -> Callable[[Row], bool]:
    """`row -> whether it still holds its issues open`: its effective strategy
    is post-merge and it is not walk-verified. A row citing the run's spec is
    judged with that spec's section and the shape's default; any other row as
    `fr.acceptance.walks.holds_open` does. A strategy fr cannot read holds the
    issue open — a premature close is the worse error."""
    from fr.acceptance.walks import holds_open, walk_verified
    from fr.requirements import rows_citing, run_spec
    from fr.verification.model import StrategyError
    from fr.verification.rows import shape_default, spec_verification
    from fr.verification.spec_section import SectionError

    spec_rel = run_spec(state)
    ours: set[str] = set()
    verification = None
    if spec_rel is not None and spec_ref is not None:
        try:
            verification = spec_verification(repo_root, spec_rel, shape_default(repo_root, state))
            ours = {r.id for r in rows_citing(matrix, spec_ref)}
        except SectionError, OSError:
            verification = None

    def holds(row: Row) -> bool:
        if verification is None or row.id not in ours:
            return holds_open(row, repo_root)
        if walk_verified(row):
            return False
        try:
            return verification.is_post_merge(row)
        except StrategyError:
            return True

    return holds


def _post_merge_owed(repo_root: Path, state: RunState) -> str:
    """Every row citing the run's spec whose effective strategy is post-merge
    (spec 2026-09-28 §F, 2026-10-06 §B), or `None.`."""
    from fr.settings import disabled, disabled_because

    if disabled(repo_root, "acceptance"):
        return disabled_because("acceptance", "no acceptance rows") + "."

    from fr.acceptance.fold import has_fragments
    from fr.acceptance.model import AcceptanceError
    from fr.requirements import load_spec_matrix, run_spec
    from fr.verification.rows import shape_default, spec_verification
    from fr.verification.spec_section import SectionError

    spec_rel = run_spec(state)
    if spec_rel is None or not has_fragments(repo_root):
        return "None."
    try:
        matrix, spec_ref = load_spec_matrix(repo_root, spec_rel)
        verification = spec_verification(repo_root, spec_rel, shape_default(repo_root, state))
    except (AcceptanceError, SectionError) as e:
        return _unavailable(repo_root, e)
    lines = post_merge_owed_lines(matrix, spec_ref, verification)
    return "\n".join(lines) if lines else "None."


def _unavailable(repo_root: Path, e: Exception) -> str:
    """`Not available: <e>` with every path made repo-relative: a PR body is public and
    must never carry the operator's absolute local path (p3-r5)."""
    text = str(e)
    roots = {str(repo_root), str(repo_root.resolve())}
    for root in sorted(roots, key=len, reverse=True):
        text = text.replace(root.rstrip("/") + "/", "").replace(root, ".")
    return f"Not available: {text}"


def _op_command(op: Op) -> str:
    if op.apply:
        return f"fr ops apply {op.id}"
    if op.check is None:
        return f"fr ops attest {op.id} --note '<what you did>'"
    return f"fr ops status {op.id}"


def _manual_operations(repo_root: Path, state: RunState) -> str:
    """The plan's ops (spec 2026-10-22-fr-ops R13): each with its phase, its last
    RECORDED state (or "never checked") and its command, then who owns them, or
    `None.`. Folds the journal; never runs a probe; never refuses `deliver`."""
    from fr.acceptance.model import AcceptanceError
    from fr.ops.evidence import JournalEvidence, recorded_state
    from fr.ops.load import OpsLoadError, load_ops
    from fr.verification.exit import run_plan_dir

    try:
        plan_dir = run_plan_dir(repo_root, state)
        if plan_dir is None:
            return "None."
        ops = [lo for lo in load_ops(plan_dir, repo_root).ops if not lo.runbook]
    except (AcceptanceError, OpsLoadError) as e:
        return _unavailable(repo_root, e)
    if not ops:
        return "None."
    journal = JournalEvidence(repo_root, plan_id(plan_dir))
    lines = [
        f"- `{lo.op.id}` [{lo.op.phase}] — {lo.op.summary} — "
        f"{recorded_state(lo, journal.latest(lo.op.id, runbook=False))} — "
        f"`{_op_command(lo.op)}`"
        for lo in ops
    ]
    lines.append(
        f"\nThe DevOps stage owns these (`fr ops gate --run {state.run}`): the PR holds on "
        "`gate:ops-pre` and `gate:ops-post` until they pass, and `deliver` does not wait for them."
    )
    return "\n".join(lines)


_SETTLE_SOURCES = {
    "default": "default",
    "repo": "repo setting",
    "spec": "spec override",
    "journal": "debug-journal override",
}


class PrBodyRefused(Exception):  # noqa: N818 — a refusal, like the rest of `deliver`'s
    """The body cannot be rendered truthfully; the message names the cause and the fix."""


def _settle_section(repo_root: Path, state: RunState) -> str:
    """The `## PR settle` body (R7): known before the resolve, so it names the modes, not
    the PR's state, which is the `settle` witness's value (`fr run status`). An unreadable
    override or setting refuses the render (l-errors-r8)."""
    from fr.settings import SettingsError
    from fr.settle.model import SettleRefused
    from fr.settle.modes import run_modes

    try:
        modes = run_modes(repo_root, state)
    except SettleRefused as e:
        raise PrBodyRefused(
            f"the PR settle modes cannot be read: {' '.join(str(e).split())}. Fix the "
            "`settle.` line in the spec's `## Verification` (`settle.<conflicts|ci>: "
            "<off|report|fix> — <reason>`, the reason required), then resolve again"
        ) from e
    except SettingsError as e:
        raise PrBodyRefused(
            f"the PR settle modes cannot be read: {' '.join(str(e).split())}. Fix "
            "`git.settle` in `.fr/settings.yaml` on the default branch, then resolve again"
        ) from e
    lines = []
    for key in ("conflicts", "ci"):
        km = getattr(modes, key)
        where = _SETTLE_SOURCES[km.source] + (f": {km.reason}" if km.reason else "")
        lines.append(f"- `git.settle.{key}`: `{km.mode}` ({where})")
    if not (modes.conflicts.reason or modes.ci.reason):
        lines.append("\nThe repo setting applies.")
    return "\n".join(lines)


def _ci_line(repo_root: Path, witness: Witness) -> str:
    """A CI witness without its proof metadata (spec
    2026-10-07-cloud-triage §I step 6, p2-r8): what CI proved, never a local
    full-suite run. The gate names are the ones `.fr/ci.yaml` declares at HEAD
    and on the default branch; with none, the base branch's required checks."""
    from fr.run.ci_evidence import CiEvidenceRefused, declared_gates

    try:
        gates = declared_gates(repo_root, None)
    except CiEvidenceRefused:
        gates = None
    named = ", ".join(gates) if gates else "the base branch's required checks"
    line = f"CI (`{named}`) green on `{witness.tested}` merged with `{witness.base or 'unknown'}`"
    return f"{line}, the base it tested; {QUEUE_PROVES}" if witness.queue else line


QUEUE_PROVES = "the merge queue verifies the combination that lands"
"""What a witness relying on the queue says it does not prove (spec
2026-12-batch-queue-delivery-evidence R6): the landing combination is the queue's."""


def _log_line(witness: Witness) -> str:
    """A log witness without its code tree, and for one relying on the queue the base it was
    bound to (R6, R10)."""
    shown = f"`{replace(witness, tree=None).text()}`"
    if not witness.queue:
        return shown
    return f"{shown}, on `{witness.base}`, the newest target commit it holds; {QUEUE_PROVES}"


def _tests(repo_root: Path, state: RunState) -> str | None:
    """`deliver`'s suite evidence, or `None` when it carries none yet (spec
    2026-09-29-fr-goal-light-path §D: the PR body renders a reused unit and its
    witness). Not a required section — a body rendered before the evidence
    exists simply has no line to show."""
    record = state.steps.get("deliver")
    unit = (record.units or {}).get("step/deliver") if record is not None else None
    witness = (unit.evidence or {}).get("tests") if unit is not None else None
    if not witness:
        return None
    assert unit is not None
    # Review r2-4: a log nobody could tie to a command says so, reused or not.
    unverified = "tests" in (unit.evidence or {}).get("unobserved", "").split(",")
    caveat = (
        " (unverified: fr could not tie the log to the command that wrote it)" if unverified else ""
    )
    parsed = parse_witness(witness)
    if parsed is not None and parsed.reused_from is None and parsed.kind == "ci":
        return f"{_ci_line(repo_root, parsed)}{caveat}."
    if parsed is not None and parsed.reused_from is not None:
        source, inner, tree = parsed.reused_from, parsed.inner(), (parsed.tree or "")[:12]
        if inner.kind == "ci":
            return (
                f"{_ci_line(repo_root, inner)}, reused from `{source}` on code tree "
                f"`{tree}`, unchanged at delivery{caveat}."
            )
        return (
            f"Full suite reused from `{source}` — {_log_line(inner)}, on code tree `{tree}`, "
            f"unchanged at delivery{caveat}."
        )
    if parsed is not None and parsed.queue:
        return f"Full suite run at delivery — {_log_line(parsed)}{caveat}."
    return f"Full suite run at delivery — `{witness}`{caveat}."


def _proportionality(repo_root: Path, state: RunState) -> str:
    from fr.parser import PlanSchemaError, parse
    from fr.proportionality import run_report
    from fr.run.target import TargetError, target_ref

    plan_rel = next(
        (r.emitted["plan"] for r in state.steps.values() if r.emitted and "plan" in r.emitted),
        None,
    )
    if plan_rel is None:
        return "No plan recorded for this run."
    try:
        report = run_report(
            repo_root,
            parse(emitted_path(repo_root, plan_rel)),
            target_ref(repo_root, state.base_branch),
        )
    except (PlanSchemaError, OSError, TargetError) as e:
        return _unavailable(repo_root, e)
    return f"```text\n{report.text.rstrip()}\n```"


def _cost(repo_root: Path, state: RunState) -> str:
    from fr.run.cost import effective_entries, live_readings, load_run_usage, phase_rows, summarize
    from fr.usage.capture import live_usage

    try:
        usage = load_run_usage(repo_root, state.run)
    except Exception:  # noqa: BLE001 — a bad usage file does not stop a delivery
        usage = None
    # gh#680: `deliver` renders this before its own capture, so the file holds
    # only what the last capture on this host saw — fold a live reading over it.
    live = live_usage(repo_root, state, "deliver", os.environ, usage, ambient=True)
    entries, _replayed, _ignored = effective_entries(live)
    return cost_markdown(
        summarize(entries, list(state.steps)),
        phase_rows(state, entries),
        [entry for _host, entry in live_readings(live)],
    )


def _md_row(cells: Iterable[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def cost_markdown(
    summary: Summary, phases: Sequence[PhaseRow], sessions: Sequence[SessionEntry]
) -> str:
    """The `## Cost` body (spec 2026-10-06-cost-evidence §E, R9): the step
    table with main and subagent columns, then — when the run has agentic
    phases — the per-phase table. Same cells as `fr run cost`, through the
    same formatters in `fr.run.cost`. `sessions` are the run's live readings:
    when some have no price, a note counts them per reason, naming none
    (`fr.usage.unpriced`, super-fr#2288)."""
    from fr.run.cost import (
        DASH,
        FIGURE_COLUMNS,
        PHASE_ROLES,
        STEP_ROLES,
        count_text,
        figure_cells,
        ran_text,
        usd_text,
    )
    from fr.usage.unpriced import coverage, pr_note, total_text

    total = total_text(usd_text(summary.total), coverage(sessions))
    role_columns = [f"{role} {c}" for role in STEP_ROLES for c in FIGURE_COLUMNS]
    rows = [
        _md_row(["step", "turns", "cost", *role_columns]),
        _md_row(["---", *["---:"] * (2 + len(role_columns))]),
    ]
    rows += [
        _md_row(
            [
                r.step,
                count_text(r.turns),
                usd_text(r.usd),
                *figure_cells(r.main),
                *figure_cells(r.subagent),
            ]
        )
        for r in summary.steps
    ]
    rows.append(f"| **total** | | {total} |" + " |" * len(role_columns))
    sections = ["\n".join(rows)]
    if phases:
        phase_columns = [f"{role} {c}" for role in PHASE_ROLES for c in FIGURE_COLUMNS]
        table = [
            _md_row(["phase", "tier", "bound", "ran", *phase_columns]),
            _md_row(["---", "---", "---", "---", *["---:"] * len(phase_columns)]),
        ]
        table += [
            _md_row(
                [
                    str(p.phase),
                    p.tier or DASH,
                    p.bound or DASH,
                    ran_text(p),
                    *figure_cells(p.executor),
                    *figure_cells(p.reviewer),
                    *figure_cells(p.orchestrator),
                ]
            )
            for p in phases
        ]
        sections.append(
            "\n".join(table) + "\n\n_`ran` is shown only for an attempt that recorded its "
            "bound model; `≠` marks a phase that ran on a different model family._"
        )
    counts = f"\n\nSessions: {summary.read} read, {summary.unavailable} unavailable."
    return "\n\n".join(sections) + counts + pr_note(sessions)


def _historical(state: RunState) -> str | None:
    """Every phase reviewed before this cursor existed, by name (R9) — the
    operator's review ok is given against this list, the human control the
    historical bound's trust model rests on. `None` when there is none."""
    from fr.run.historical import historical_review_lines

    lines = historical_review_lines(state)
    return "\n".join(lines) if lines else None


def _lens_counts(state: RunState) -> dict[str, str]:
    """Per lens the files its reviewer examined, from the `lenses` evidence of the lens
    review's unit (`security=2:l-security-r1;tests=5:none`): a count or `unobserved`."""
    record = state.steps.get("lens-review")
    unit = (record.units or {}).get("step/lens-review") if record is not None else None
    witness = (unit.evidence or {}).get("lenses", "") if unit is not None else ""
    counts: dict[str, str] = {}
    for part in witness.split(";"):
        lens, _, rest = part.partition("=")
        if rest:
            counts[lens] = rest.partition(":")[0]
    return counts


def _cell(text: str) -> str:
    """`text` as one Markdown table cell: a pipe escaped, a line break a space.
    A lens reason is a journal title someone typed (review p4-r1)."""
    return " ".join(text.split()).replace("|", "\\|")


def _lens_examined(lens: str, counts: dict[str, str], reviewed: bool) -> str:
    """The `Files examined` cell. "not observable" is only an `unobserved` return
    (§3.D); a review that has not run, or a lens that joined the set after it, is
    not a review fr could not read (review p4-r2)."""
    if not reviewed:
        return "not reviewed yet"
    count = counts.get(lens)
    if count is None:
        return "not reviewed"
    return "not observable" if count == "unobserved" else count


def _lens_why(entry: LensEntry, by_id: dict[str, JournalEntry]) -> str:
    """Why a lens is in the set: each addition as `<step>[ phase N]: "<reason>"`
    (`command line` when no step was recorded), then the path rule and a matching file."""
    parts: list[str] = []
    for reason in entry.reasons:
        found = by_id.get(reason.entry)
        phase = f" phase {found.phase}" if found is not None and found.phase is not None else ""
        who = f"{reason.step}{phase}" if reason.step else "command line"
        parts.append(f'{who}: "{reason.text}"')
    if entry.rule is not None:
        where = f" ({entry.file})" if entry.file else ""
        parts.append(f"rule `{', '.join(entry.rule)}`{where}")
    return "; ".join(parts)


def _lens_finding_cells(lens: str, entries: list[JournalEntry]) -> str:
    """The lens's findings, each with its folded state, or `none`."""
    from fr.lenses.review import lens_finding_ids

    mine = lens_finding_ids(lens)
    states = effective_finding_states(entries)
    tracked = {e.resolves: e.tracked_by for e in entries if e.resolves and e.tracked_by}
    gone = superseded(entries)
    out: list[str] = []
    for e in entries:
        if e.kind != "finding" or e.resolves is not None or not mine.match(e.id) or e.id in gone:
            continue
        verdict = states.get(e.id, e.state or "open")
        if verdict in _CLOSED_OUT:
            where = tracked.get(e.id)
            out.append(f"{e.id} out of scope" + (f" ({where})" if where else ""))
        else:
            out.append(f"{e.id} {verdict}")
    return ", ".join(out) or "none"


def _lens_config_changed(
    repo_root: Path, merge_base: str | None, changed: tuple[str, ...] | None
) -> bool:
    """Did this branch change `.fr/lenses.yaml`? Its text at the merge-base and at HEAD
    (`fr.config.space.at_pair`): never under quiet and stealth, where a feature branch
    cannot change configuration (spec 2026-11-19-event-driven-a-la-carte R3)."""
    from fr.config.space import config_space
    from fr.settings import SettingsError

    if merge_base is None or LENS_CONFIG not in (changed or ()):
        return False
    try:
        base, head = config_space(repo_root).at_pair(LENS_CONFIG, merge_base, "HEAD")
    except SettingsError:
        return True
    return base != head


def _no_lens_review(repo_root: Path, state: RunState) -> str:
    """The section for a run with no `lens-review` step: its shape declares none (like
    `fr-debugging`), its run predates the step, or, when the shape cannot be resolved or
    parsed (`WorkflowError`, an unreadable file), that error, never a guess (l-errors-r4)."""
    from fr.workflow.model import WorkflowError
    from fr.workflow.resolve import recorded_workflow

    try:
        manifest = recorded_workflow(state.workflow, repo_root)
    except (WorkflowError, OSError) as e:
        return f"fr could not read the workflow shape: {e}"
    if any(step.id == "lens-review" for step in manifest.steps):
        return "This run predates review lenses."
    return "This workflow has no lens review."


def _release_note(repo_root: Path, state: RunState) -> str:
    """The `## Release note` body: the fragment's bump and summary, read from the feature
    root (quiet, stealth) or `.changes/` (repo); one line naming the fix when there is none.
    Outside `repo` the summary was never reviewed in a diff: it renders as the release renders
    it, `inert_summary`'s one code span (p5-r3)."""
    from fr.artifacts.paths import REPO
    from fr.change.model import inert_summary
    from fr.change.read import FragmentProblemError, located
    from fr.settings import SettingsError

    branch = getattr(state, "branch", None)
    if not isinstance(branch, str) or not branch:
        return "The run names no branch, so its change fragment cannot be read."
    try:
        found, placement = located(repo_root, branch)
    except FragmentProblemError as e:  # the file and the field only: this text is published
        return f"The change fragment `{e.where}` is invalid or unreadable (`{e.field}`)."
    except SettingsError:
        return "The change fragment cannot be read: the artifact root is unavailable."
    if found is None:
        return (
            "No change fragment. A change that needs a release adds one with "
            '`fr change add --bump <patch|minor|major> --summary "<one line>"`.'
        )
    summary = found.summary if placement == REPO else inert_summary(found.summary)
    return f"**{found.bump}**: {summary}"


def _review_lenses(repo_root: Path, state: RunState) -> str:
    """The `## Review lenses` body (spec 2026-11-12-review-lenses R12, §3.D). Not a
    required section: an older live body that lacks it still passes `missing_sections`."""
    from fr.lenses.accumulate import lens_set
    from fr.lenses.model import LensError

    if "lens-review" not in state.steps:
        return _no_lens_review(repo_root, state)
    try:
        lenses = lens_set(repo_root, state)
    except LensError as e:
        return f"The lens set could not be read: {e}"
    entries = [e for _scope, _slug, es in _journals(repo_root, state) for e in es]
    note = (
        f"\n\nThis branch changed the repo's lens config (`{LENS_CONFIG}`)."
        if _lens_config_changed(repo_root, lenses.merge_base, lenses.changed)
        else ""
    )
    # What `lens_set` warned about (a journalled lens the repo since disabled, a
    # repo with no remote) is part of why the section reads as it does (review p4-r4).
    note += "".join(f"\n\nNote: {' '.join(w.split())}" for w in lenses.warnings)
    if not lenses.lenses:
        return "No lens was requested for this change." + note
    counts = _lens_counts(state)
    reviewed = state.steps["lens-review"].state == "done"
    by_id = {e.id: e for e in entries}
    rows = [
        _md_row(
            _cell(cell)
            for cell in (
                e.lens,
                _lens_why(e, by_id),
                _lens_examined(e.lens, counts, reviewed),
                _lens_finding_cells(e.lens, entries),
            )
        )
        for e in lenses.lenses
    ]
    head = [_md_row(("Lens", "Why", "Files examined", "Findings")), _md_row(("---",) * 4)]
    if not reviewed:
        note = "\n\nThe lens review has not run yet." + note
    return "\n".join([*head, *rows]) + note


# --- the spec a reviewer cannot diff (spec 2026-12-03-metadata-off-product-branch R17, R18) ---


def _pinned_link(repo_root: Path, file: Path) -> str | None:
    """The web link to the artifact *file* at the commit the
    artifact checkout stands on: under `repo` the PR head, under quiet the `fr` branch's
    commit `fr push` pushed, below the feature's directory. None when git or the origin
    cannot say, when the commit is on no remote branch (a link to a commit the forge does
    not hold is wrong), and under stealth, whose artifacts sit in a tracking clone of
    another repository than the one the link would name; a body never prints a wrong link."""
    from fr import _hosts
    from fr.artifacts.paths import artifact_root
    from fr.git import git_answer

    root = artifact_root(repo_root)
    if _hosts.origin_slug(root) != _hosts.origin_slug(repo_root):
        return None
    top = git_answer(root, "rev-parse", "--show-toplevel")
    head = git_answer(root, "rev-parse", "HEAD")
    if top.returncode != 0 or head.returncode != 0:
        return None
    sha = head.stdout.strip()
    pushed = git_answer(root, "branch", "-r", "--contains", sha)
    if pushed.returncode != 0 or not pushed.stdout.strip():
        return None
    try:
        path = file.resolve().relative_to(Path(top.stdout.strip()).resolve())
    except ValueError:
        return None
    return _hosts.blob_url(repo_root, sha, path.as_posix())


_NEUTRAL_REF = re.compile(rf"(?<!`)(?:{_ISSUE_REF_GITHUB.pattern})")


def _neutralise_closing(text: str) -> str:
    """Pasted spec text must not close an issue at merge: on every line that carries a
    closing keyword, each issue reference outside a code span or fenced block is wrapped
    in backticks (GitHub acts on neither a code span nor fr's own `closing_refs`). fr's
    own `Closes` lines never pass here. Which lines are prose is `_prose_lines`'s answer,
    read as GitHub reads it (lens l-security-r1): a second fence reader here disagreed
    with the gate's on a backtick info string and on a shorter closing fence."""
    lines = text.splitlines(keepends=True)
    prose = list(_prose_lines("".join(lines), as_github=True))
    assert len(prose) == len(lines)  # the same splitting, so the same lines
    out = []
    for line, item in zip(lines, prose, strict=True):
        if item is not None and _KEYWORD.search(item[1]):
            body = item[0]
            spans = [(c.start(), c.end()) for c in _CODE_SPAN.finditer(body)]
            body = _NEUTRAL_REF.sub(
                lambda r, spans=spans: (  # type: ignore[misc]
                    r.group(0)
                    if any(lo <= r.start() < hi for lo, hi in spans)
                    else f"`{r.group(0)}`"
                ),
                body,
            )
            line = body + line[len(item[0]) :]
        out.append(line)
    return "".join(out)


def _link_line(label: str, url: str | None) -> list[str]:
    return [f"[{label}]({url})"] if url else []


def _details(summary: str, body: str, link: list[str]) -> str:
    return "\n".join(
        ["<details>", f"<summary>{summary}</summary>", "", body, "", "</details>", *link]
    )


class _SpecUnreadError(Exception):
    """The run names a spec that cannot be read: never "this run has none" (l-errors-r4)."""

    def __init__(self, rel: str, error: BaseException) -> None:
        super().__init__(f"the spec `{rel}` cannot be read ({error})")
        self.rel = rel
        self.error = error


def _run_spec_text(repo_root: Path, state: RunState) -> tuple[str, str] | None:
    """`(spec rel, its text)` for the run's spec, or None when it has none. `_SpecUnreadError`
    when it names one that cannot be read."""
    from fr.requirements import run_spec

    rel = run_spec(state)
    if rel is None:
        return None
    try:
        return rel, emitted_path(repo_root, rel).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise _SpecUnreadError(rel, e) from e


def _fence_pointer(repo_root: Path, rel: str) -> str:
    """One line instead of a pasted block that opens a code fence it never closes: the rest of
    the body would read as code, and the `Closes` lines would stop closing their issues."""
    url = _pinned_link(repo_root, emitted_path(repo_root, rel))
    where = f"[the spec at the pushed commit]({url})" if url else f"`{place_of(repo_root, rel)}`"
    return f"Not pasted, because it leaves a code block open: see {where}."


def _requirements(repo_root: Path, state: RunState) -> str:
    """The `## Requirements` body: the spec's table, verbatim, collapsed, then a link to
    the spec file. A run with no spec, and a spec with no table, say so in one line."""
    from fr.requirements import requirements_text

    try:
        spec = _run_spec_text(repo_root, state)
    except _SpecUnreadError as e:
        return unread_line(repo_root, "the spec", e.rel, e.error, emitted_path(repo_root, e.rel))
    if spec is None:
        return "No spec: this run has none, so there are no requirements to show."
    rel, text = spec
    table = requirements_text(text)
    if table is None:
        return f"The spec `{place_of(repo_root, rel)}` has no Requirements table."
    if leaves_fence_open(table):
        return _fence_pointer(repo_root, rel)
    return _details(
        "Requirements",
        _neutralise_closing(table),
        _link_line(
            "the spec at the pushed commit", _pinned_link(repo_root, emitted_path(repo_root, rel))
        ),
    )


def _test_plan(repo_root: Path, state: RunState) -> str:
    """The `## Test Plan` body: the spec's Test Plan, collapsed, with the link."""
    from fr.spec import TestPlanHeadingError, test_plan_section

    try:
        spec = _run_spec_text(repo_root, state)
    except _SpecUnreadError as e:
        return unread_line(repo_root, "the spec", e.rel, e.error, emitted_path(repo_root, e.rel))
    if spec is None:
        return "No spec: this run has none."
    rel, text = spec
    try:
        section = test_plan_section(text, source=rel)
    except TestPlanHeadingError as e:  # a heading it cannot read is no "has none" (r4)
        return unread_line(repo_root, "the Test Plan of", rel, e, emitted_path(repo_root, rel))
    if section is None or not section.strip():
        return f"The spec `{place_of(repo_root, rel)}` has no Test Plan."
    if leaves_fence_open(section):
        return _fence_pointer(repo_root, rel)
    return _details(
        "Test Plan",
        _neutralise_closing(section.strip("\n")),
        _link_line(
            "the spec at the pushed commit", _pinned_link(repo_root, emitted_path(repo_root, rel))
        ),
    )


def _phase_state(phase: object) -> str:
    from fr.render import plan_locally_complete

    if plan_locally_complete(phase):  # type: ignore[arg-type]
        return "complete"
    ticked = any(
        s.state in ("x", "-")
        for s in phase.state.steps.values()  # type: ignore[attr-defined]
    )
    return "in progress" if ticked else "not started"


def _plan_phases(repo_root: Path, state: RunState) -> str:
    """The `## Plan` body: each phase's number, title and state, then a link to the plan."""
    from fr.parser import PlanSchemaError, parse

    plan_rel = next(
        (r.emitted["plan"] for r in state.steps.values() if r.emitted and "plan" in r.emitted),
        None,
    )
    if plan_rel is None:
        return "No plan recorded for this run."
    try:
        plan = parse(emitted_path(repo_root, plan_rel))
    except (PlanSchemaError, OSError) as e:
        return _unavailable(repo_root, e)
    lines = [f"- Phase {p.phase.number}: {p.phase.title} ({_phase_state(p)})" for p in plan.phases]
    return "\n".join(
        [
            *lines,
            *_link_line(
                "the plan at the pushed commit",
                _pinned_link(repo_root, emitted_path(repo_root, plan_rel) / "_meta.yaml"),
            ),
        ]
    )


_CUTTABLE = (HEADING_TEST_PLAN, HEADING_PLAN, HEADING_SHAPE, HEADING_REVIEW_LENSES, HEADING_TESTS)
"""The sections `_cut_for_size` shortens first: none holds a line `deliver` reads."""


def _cut_link(repo_root: Path, state: RunState, heading: str) -> str:
    """Where a cut section's content lives, as the words after `cut for size: `: the Test
    Plan's and Requirements' spec, the Plan's own file, the Shape's `<run>.shape.md`, the
    Findings' plan journal, and for the review lenses and tests the run's cursor. Always a
    link to a pushed commit, else a plain pointer, never an empty link."""
    from fr.requirements import run_spec
    from fr.run.model import run_path
    from fr.shape import shape_path

    file: Path | None = None
    prefix = ""
    if heading in (HEADING_TEST_PLAN, HEADING_REQUIREMENTS):
        spec = run_spec(state)
        file = emitted_path(repo_root, spec) if spec else None
    elif heading == HEADING_PLAN:
        plan = _plan_rel(state)
        file = emitted_path(repo_root, plan) / "_meta.yaml" if plan else None
    elif heading == "## Findings":
        plan = _plan_rel(state)
        if plan:
            from fr.journal.model import journal_path

            file = journal_path(repo_root, "plan", Path(plan).name)
    elif heading == HEADING_SHAPE:
        file = shape_path(repo_root, state.run)
    else:
        prefix = "the run's cursor: "
        file = run_path(repo_root, state.run)
    return prefix + (
        (_pinned_link(repo_root, file) if file else None) or "the files under the feature root"
    )


def _plan_rel(state: RunState) -> str | None:
    return next(
        (r.emitted["plan"] for r in state.steps.values() if r.emitted and "plan" in r.emitted),
        None,
    )


def _cut_section(body: str, headings: Sequence[str], repo_root: Path, state: RunState) -> str:
    out: list[str] = []
    for part in body.split("\n\n## "):
        heading = "## " + part.split("\n", 1)[0].removeprefix("## ")
        if heading in headings:
            link = _cut_link(repo_root, state, heading)
            out.append(f"{heading.removeprefix('## ')}\n\ncut for size: {link}")
        else:
            out.append(part)
    return "\n\n## ".join(out)


def _cut_for_size(body: str, repo_root: Path, state: RunState) -> str:
    """R18, in the order it is applied, measuring after each step: over `BODY_SIZE_LIMIT`,
    (1) the `_CUTTABLE` sections are cut to one line, `cut for size: <link to their own
    file>`; (2) the Findings are cut to a link to the plan journal; (3) the Requirements
    are cut to a link to the spec; (4) still over, the render is refused, naming the durable
    render and `forge.pr_body: minimal`. `deliver` reads only the headings, the owed
    `Closes` lines and the historical-review lines, so those are never cut. The headings
    stay."""
    steps = ((*_CUTTABLE,), ("## Findings",), (HEADING_REQUIREMENTS,))
    for headings in steps:
        if len(body) <= BODY_SIZE_LIMIT:
            return body
        body = _cut_section(body, headings, repo_root, state)
    if len(body) > BODY_SIZE_LIMIT:
        raise PrBodyRefused(
            f"the PR body is {len(body):,} characters after every section deliver does not "
            f"read was cut, over the forge's limit of {BODY_SIZE_LIMIT:,}: what is left are the "
            "owed `Closes` lines and the historical reviews, which must stay. Set "
            "`forge.pr_body: minimal` to keep the live body plain and the full render in "
            "the durable `runs/<run-id>.pr-body.md`, or split the work"
        )
    return body


def _obligation_sections(root: Path, state: RunState) -> tuple[str, str, str]:
    from fr.run.followup import is_debug, obligations
    from fr.settings import SettingsError

    if not is_debug(state):
        return (
            _pre_merge_owed(root, state),
            _post_merge_owed(root, state),
            _manual_operations(root, state),
        )
    try:
        data = obligations(root, state, reviewed=True).declaration
    except (OSError, ValueError, SettingsError) as exc:
        raise PrBodyRefused(f"Cannot render debug followup: {exc}") from exc
    assert data
    if data.none:
        return "None.", "None.", f"No follow-up: {data.none}"

    def human(phase: str) -> str:
        return (
            "\n".join(
                f"- `{s.id}` [{s.env or 'unscoped'}] {s.action} — expect {s.expect}"
                for s in data.tester
                if s.phase == phase
            )
            or "None."
        )

    manual = "\n".join(
        f"- `{op.id}` [{op.phase}, {op.env or 'unscoped'}] {op.summary} — "
        f"`{_op_command(op)} --run {state.run}`"
        for op in data.ops
    )
    return human("pre-merge"), human("post-merge"), manual or "None."


def render_pr_body(repo_root: Path, state: RunState, checks: ClosureChecks | None = None) -> str:
    """The PR body fr owns: every `REQUIRED_SECTIONS` heading, in order, plus
    `## Historical reviews` when the run has any. The agent may add a summary
    above it; it may not drop a section."""
    from fr.shape import shape_section

    required = set(required_sections(_body_settings(repo_root)))
    inside, outside, defects = _findings(repo_root, state)
    parts = [
        f"{_RENDER_MARKER}{state.run}; edit above this line only -->",
        HEADING_REQUIREMENTS,
        _requirements(repo_root, state),
        HEADING_TEST_PLAN,
        _test_plan(repo_root, state),
        HEADING_PLAN,
        _plan_phases(repo_root, state),
        *([HEADING_KNOWN_DEFECTS, "\n".join(defects)] if defects else []),
        "## Findings",
        "\n".join(inside) if inside else "None.",
        "## Out-of-scope findings",
        render_out_of_scope(outside),
        HEADING_SHAPE,
        shape_section(repo_root, state),
    ]
    parts += [HEADING_RELEASE_NOTE, _release_note(repo_root, state)]
    parts += [HEADING_REVIEW_LENSES, _review_lenses(repo_root, state)]
    historical = _historical(state)
    if historical is not None:
        from fr.run.historical import HISTORICAL_HEADING

        parts += [HISTORICAL_HEADING, historical]
    pre, post, manual = _obligation_sections(repo_root, state)
    parts += [
        "## Pre-merge verification owed",
        pre,
        "## Post-merge verification owed",
        post,
        "## Manual operations",
        manual,
    ]
    if "## PR settle" in required:
        parts += ["## PR settle", _settle_section(repo_root, state)]
    parts += [
        HEADING_OWED_DISCHARGED,
        _owed_discharged(repo_root, state, checks),
    ]
    tests = _tests(repo_root, state)
    if tests is not None:
        parts += [HEADING_TESTS, tests]
    if "## Proportionality" in required:
        parts += ["## Proportionality", _proportionality(repo_root, state)]
    if "## Cost" in required:
        parts += ["## Cost", _cost(repo_root, state)]
    return _cut_for_size("\n\n".join(parts) + "\n", repo_root, state)
