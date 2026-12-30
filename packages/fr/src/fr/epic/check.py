"""`fr epic check`: what one epic's checks read beyond its own file (spec
2026-11-29-epics-architect R3, R6, R7, R9, R10).

`check_epic` returns a list of `Problem`s, one group of rules at a time: the structure
validator's (`_structure`), the decisions and the journal that backs them (`_decisions`),
the rules that read other files (`_cross_file`), the relationships with other charts
(`fr.epic.links.problems`, over the input `checkout_charts` reads), and, when asked, the
ready check (`_readiness`). `check_spec_links` is the one repo-wide group: the spec keys
that belong to no epic. No forge access lives here: the issue states a ready check needs
come in through the `IssueStates` port (`fr.epic.ready`). A group of the forge plan is one
more function in the concatenation, never an edit to these.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from fr.acceptance.logical import EPIC_KINDS, resolve_logical_at
from fr.acceptance.model import AcceptanceError
from fr.artifacts.layout import layout_for
from fr.epic.index import Behind, check_index
from fr.epic.links import Charts, charts_from, held
from fr.epic.links import problems as relationship_problems
from fr.epic.model import Epic, EpicError, parse_epic
from fr.epic.ready import IssueStates, OfflineIssues, ready
from fr.epic.speclink import SpecLink, malformed_keys, read_specs, spec_links, spec_name
from fr.issue_relations import IssueState, NativeSnapshot, QualifiedIssue
from fr.journal.model import (
    JournalEntry,
    JournalParseError,
    read_journal,
)


@dataclass(frozen=True)
class Problem:
    """One thing `fr epic check` refuses: a stable *code* and a human *message*."""

    code: str
    message: str


@dataclass(frozen=True)
class LoadedEpic:
    epic: Epic
    path: Path
    archived: bool


def epic_files(root: Path, slug: str) -> list[tuple[Path, bool]]:
    """Every file holding epic *slug*, live then archived, each with whether it is archived."""
    layout = layout_for(Path(root), read_only=True)
    kinds = EPIC_KINDS if layout.archives else EPIC_KINDS[:1]
    places = [(layout.path(kind, slug), kind != EPIC_KINDS[0]) for kind in kinds]
    return [(path, archived) for path, archived in places if path.is_file()]


def locate_epic(root: Path, slug: str) -> tuple[Path, bool]:
    """The file epic *slug* resolves to, live then archived, and whether it is archived
    (under quiet and stealth: closed); `EpicError` when there is none."""
    try:
        found = resolve_logical_at(f"epic:{slug}", root)
    except AcceptanceError as e:
        raise EpicError(str(e)) from e
    if found is None:
        raise EpicError(f"no epic {slug!r}: neither a live nor an archived epic file")
    if any(archived and path == found.path for path, archived in epic_files(root, slug)):
        return found.path, True
    from fr.epic.root import closed

    return found.path, slug in closed(root)  # a closed record is "archived" off repo (R8)


def live_slugs(root: Path) -> list[str]:
    """Every live epic's slug, sorted; a closed
    one (`fr.epic.root.closed`) is not live."""
    from fr.epic.root import closed

    shut = closed(root)
    return sorted(set(layout_for(Path(root), read_only=True).held(EPIC_KINDS[0])) - set(shut))


def checkout_charts(root: Path, edited: Mapping[str, Path] | None = None) -> Charts:
    """Every chart as a reader of the checkout sees it, live and closed (archived under
    `repo`): the input `fr.epic.links` judges. The specs that name each and the closed records
    are read when first asked for, once. *edited* reads a chart from that file instead
    (`fr epic save`'s copy)."""
    from fr.epic import root as epic_root

    layout = layout_for(Path(root), read_only=True)
    live = layout.held(EPIC_KINDS[0])
    places = dict(live)
    archived: dict[str, Path] = {}
    if layout.archives:
        archived = {s: p for s, p in layout.held(EPIC_KINDS[1]).items() if s not in live}
        places |= archived
    names = {slug: layout.name_of(path) for slug, path in places.items()}
    places |= dict(edited or {})
    texts: dict[str, tuple[str, str]] = {}
    unread: dict[str, str] = {}
    for slug, path in places.items():
        try:
            texts[slug] = (names.get(slug, str(path)), path.read_text())
        except (OSError, UnicodeError) as e:
            unread[slug] = str(e)
    specs = cache(lambda: read_specs(root))  # one read, for the links and the unread ones
    return charts_from(
        texts,
        closed=lambda: {*archived, *epic_root.closed(root)},
        specs=lambda: specs().links,
        unread=unread,
        unread_specs=lambda: [u for u in (*specs().unread, *specs().malformed) if u.archived],
    )


def load_epic(root: Path, slug: str) -> LoadedEpic:
    """Epic *slug*, parsed. `EpicError` when it is missing or its grammar cannot be read."""
    path, archived = locate_epic(root, slug)
    try:
        text = path.read_text()
    except (OSError, UnicodeError) as e:
        # by its name on the branch: a reader's copy is gone when the command ends
        named = layout_for(Path(root), read_only=True).name_of(path)
        raise EpicError(f"cannot read {named}: {e}") from e
    return LoadedEpic(parse_epic(text), path, archived)


def check_epic(
    root: Path,
    slug: str,
    *,
    ready_for: str | None = None,
    issues: IssueStates | None = None,
    path: Path | None = None,
    charts: Charts | None = None,
) -> list[Problem]:
    """Every problem with epic *slug*, in the order of the groups. *ready_for* adds the
    ready check for that sub-feature, read through *issues* (default: offline). *path*
    reads the epic from that file instead of the one *slug* resolves to (`fr epic save`'s
    copy, spec 2026-12-09-epics-off-repo R6), also among the other charts; its journal and
    every other file are read from *root* as always. *charts*: every chart, read once by a
    caller that checks several (`checkout_charts`)."""
    edited = path is not None
    if path is None:
        path, _ = locate_epic(root, slug)
    problems = _structure(path)
    try:
        epic = parse_epic(path.read_text())
    except EpicError:
        return problems  # the structure problem is the parse error; nothing else can be read
    problems += _decisions(root, slug, epic)
    if charts is None:
        charts = checkout_charts(root, {slug: path} if edited else None)
    if slug not in charts.charts:
        # the file was found by another spelling (a filesystem that ignores case): the charts
        # are keyed by the stored one, so no check of another chart could find this one
        why = charts.unread.get(slug)
        raise EpicError(f"no epic {slug!r}" + (f": {why}" if why else ""))
    problems += _cross_file(root, slug, epic, charts.specs_of(slug))
    problems += [Problem(code, why) for code, why in relationship_problems(charts, slug)]
    if ready_for is not None:
        problems += _readiness(root, slug, epic, ready_for, issues or OfflineIssues(), charts)
    return problems


def check_published(
    epic: Epic,
    slug: str,
    checkout: str,
    authoritative: str | None,
    body: str,
    parent: NativeSnapshot,
    *,
    revision: Behind | None = None,
    closed: bool = False,
) -> tuple[list[Problem], list[str]]:
    """Compare only the owned span and charted edges. Extra children are informative.
    *revision*: the saved chart the index was proved to hold (`Source.superseded`)."""
    problems: list[Problem] = []
    notes: list[str] = []
    if revision and closed:
        # its own chart did not change, and fr publishes no closed epic again
        notes.append(f"the index {revision.why}; it stays as it is")
    elif revision:
        behind = f"the index {revision.why}; preview a refresh with `fr epic publish {slug}`"
        problems.append(Problem("index-behind", behind))
    elif why := check_index(body, slug, checkout, authoritative, closed=closed):
        problems.append(Problem("index", why))
    if parent.children is None:
        return problems, [*notes, "native links unchecked: this forge has no sub-issues"]
    linked: set[QualifiedIssue] = set()
    for child in parent.children:
        if child.state is IssueState.UNKNOWN or child.identity in linked:
            raise EpicError(f"unreadable native child {child.identity}")
        linked.add(child.identity)
    for sf in epic.sub_features:
        if sf.issue is not None:
            identity = QualifiedIssue.parse(sf.issue, repo=parent.identity.repo)
            if identity not in linked:
                problems.append(Problem("missing-link", f"{sf.id}: {identity} is not linked"))
            else:
                linked.remove(identity)
    notes.extend(f"extra child: {identity}" for identity in sorted(linked))
    return problems, notes


def _structure(path: Path) -> list[Problem]:
    from fr.artifacts.structure import validate_epic

    return [Problem("structure", m) for m in validate_epic(path)]


def _journal(root: Path, scope: str, slug: str) -> list[JournalEntry] | None:
    """The entries of a journal, `[]` for one that does not exist, `None` when unreadable."""
    try:
        return read_journal(root, scope, slug)[0]  # type: ignore[arg-type]
    except JournalParseError:
        return None


def _decisions(root: Path, slug: str, epic: Epic) -> list[Problem]:
    entries = _journal(root, "epic", slug)
    if entries is None:
        return [Problem("journal-unreadable", f"the journal of epic {slug} cannot be parsed")]
    by_id = {e.id: e for e in entries}
    problems: list[Problem] = []
    named: set[str] = set()
    for row in epic.decisions:
        named.add(row.journal)
        entry = by_id.get(row.journal)
        where = f"line {row.line}: {row.id}'s Journal `{row.journal}`"
        if entry is None:
            problems.append(
                Problem("decision-entry-missing", f"{where} names no entry of the epic's journal")
            )
        elif entry.kind != "decision":
            problems.append(
                Problem("decision-entry-kind", f"{where} names a {entry.kind}, not a decision")
            )
        else:
            problems += _answered(root, where, entry)
            if row.text.strip().lower() == "withdrawn" and entry.supersedes is None:
                problems.append(
                    Problem(
                        "decision-withdrawn-unbacked",
                        f"{where}: {row.id} is withdrawn, but its entry supersedes none "
                        "(append a decision entry with `supersedes=` that withdraws it)",
                    )
                )
    superseded = {e.supersedes for e in entries if e.supersedes is not None}
    for entry in entries:
        if entry.kind == "decision" and entry.id not in named and entry.id not in superseded:
            problems.append(
                Problem(
                    "decision-orphan",
                    f"decision entry `{entry.id}` is named by no row of ## Decisions "
                    "and superseded by no later entry",
                )
            )
    return problems


def _answered(root: Path, where: str, entry: JournalEntry) -> list[Problem]:
    """A decision is the operator's, or imported from an entry that exists."""
    if entry.imported is not None:
        scope, _, rest = entry.imported.partition(":")
        target_slug, _, target_id = rest.partition("#")
        target = _journal(root, scope, target_slug)
        if target is None or not any(e.id == target_id for e in target):
            return [
                Problem(
                    "decision-import-dangling",
                    f"{where}: `{entry.id}` imports {entry.imported}, which does not exist",
                )
            ]
        return []
    if entry.decided_by != "operator":
        return [
            Problem(
                "decision-unanswered",
                f"{where}: `{entry.id}` carries neither `decided_by=operator` nor `imported=`",
            )
        ]
    return []


def _cross_file(root: Path, slug: str, epic: Epic, links: list[SpecLink]) -> list[Problem]:
    """*links*: the specs that name epic *slug*."""
    problems: list[Problem] = []
    files = epic_files(root, slug)
    if any(a for _, a in files) and any(not a for _, a in files):
        problems.append(
            Problem(
                "slug-duplicate", f"epic {slug} exists both live and archived: one file per slug"
            )
        )
    layout = layout_for(root, read_only=True)
    held = {s.id for s in epic.sub_features}
    live_by_sub: dict[str, list[SpecLink]] = {}
    for link in links:
        if link.sub_feature not in held:
            problems.append(
                Problem(
                    "spec-link-dangling",
                    f"{spec_name(layout, link.path)} names {slug}#{link.sub_feature}, "
                    "which is no sub-feature of this epic",
                )
            )
        if not link.archived:
            live_by_sub.setdefault(link.sub_feature, []).append(link)
    for sub, specs in sorted(live_by_sub.items()):
        if len(specs) > 1:
            problems.append(
                Problem(
                    "spec-link-duplicate",
                    f"{sub} is named by {len(specs)} live specs: "
                    + ", ".join(spec_name(layout, s.path) for s in specs),
                )
            )
    return problems


def check_spec_links(root: Path) -> list[Problem]:
    """The spec-link problems that belong to no one epic (R9): a spec whose `epic:` key is
    malformed, and a live spec whose key names an epic that does not exist, live or
    archived. Read once per `fr epic check`, never once per epic. An archived spec is
    frozen, so only its grammar is read."""
    problems = [Problem("spec-link-malformed", why) for _, why in malformed_keys(root)]
    layout = layout_for(root, read_only=True)
    for link in spec_links(root):
        if not link.archived and not epic_files(root, link.epic):
            problems.append(
                Problem(
                    "spec-link-unresolved",
                    f"{spec_name(layout, link.path)} names epic {link.epic}, "
                    "and there is no such epic, live or archived",
                )
            )
    return problems


def _readiness(
    root: Path, slug: str, epic: Epic, sub_feature: str, issues: IssueStates, charts: Charts
) -> list[Problem]:
    try:
        reasons = ready(epic, sub_feature, charts.specs_of(slug), issues)
    except EpicError as e:
        return [Problem("not-ready", str(e))]
    reasons += held(charts, slug, sub_feature, issues)
    return [Problem("not-ready", reason) for reason in reasons]
