"""Which epic child an issue is, asked before a run or a question starts (gh#2170).

A request often names an issue number alone. The chart that lists the issue says which child it
is, so it is looked up in every live chart as it LANDED: at the tip of the branch that holds
epics (the default branch under `repo`, the placement branch under quiet and stealth), fetched
first, not in a checkout that may be behind it or hold an unreviewed edit. Whether the child is
started or its needs are delivered is read there too, beside the checkout's own specs. A chart
that cannot be read, or an issue that two rows name, is an `EpicError`: "not a child" is said only
when every chart was read. A closed chart (an archived one under `repo`) is read too, as the
target of a relationship only (spec 2026-12-batch-epic-relationships R4).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.layout import layout_for
from fr.artifacts.view import ArtifactView, view_for
from fr.epic.links import Charts, charts_from, held, parse_text
from fr.epic.model import Epic, EpicError, SubFeature
from fr.epic.ready import IssueStates, OfflineIssues, State, ready
from fr.epic.root import closed, closed_at
from fr.epic.speclink import (
    SpecLink,
    Specs,
    UnreadSpec,
    landed_specs,
    read_specs,
    spec_epic,
    spec_name,
)
from fr.ghclient import GhClient
from fr.git import GitUnavailableError, git_answer
from fr.placement.view import PlacementView
from fr.settings import SettingsError


@dataclass(frozen=True)
class EpicChild:
    slug: str
    epic: Epic
    sub: SubFeature

    @property
    def key(self) -> str:
        """The value of the `epic:` key its spec carries."""
        return f"{self.slug}#{self.sub.id}"


class ForgeIssues:
    """`IssueStates` over the forge client's `view_issue`. An issue it cannot read, for any
    reason, is `None`: the caller says so and refuses, never guesses."""

    def __init__(self, own: str | None, make_client: Callable[[], GhClient]) -> None:
        self._own = own
        self._make = make_client
        self._client: GhClient | None = None
        self._failed = False

    def _gh(self) -> GhClient | None:
        if self._client is None and not self._failed:
            try:
                self._client = self._make()
            except Exception:
                self._failed = True
        return self._client

    def state(self, ref: str) -> State | None:
        repo, _, number = ref.rpartition("#")
        repo = repo or (self._own or "")
        client = self._gh()
        if not repo or not number.isdigit() or client is None:
            return None
        try:
            raw = str(client.view_issue(repo, int(number)).get("state", "")).lower()
        except Exception:
            return None
        return "closed" if raw == "closed" else "open" if raw == "open" else None


def _identity(ref: str, own: str) -> tuple[str, int]:
    """(repository, number) of `<n>`, `#<n>` or `<owner>/<repo>#<n>`; *own* when it names none."""
    repo, _, number = ref.strip().rpartition("#")
    if not (number.isascii() and number.isdigit()) or int(number) < 1:
        raise EpicError(f"{ref!r} is no issue reference (`#<n>` or `<owner>/<repo>#<n>`)")
    return (repo or own).lower(), int(number)


def landed_view(root: Path, *, fetch: bool) -> ArtifactView:
    """The view of the branch that holds *root*'s epics, fetched first: under stealth it is in
    another clone, which no fetch of the product repository brings up to date."""
    view = view_for(root)
    if fetch and view.ref is not None:
        remote, _, branch = view.ref.removeprefix("refs/remotes/").partition("/")
        spec = f"+refs/heads/{branch}:{view.ref}"
        try:
            done = git_answer(view.repo, "fetch", "--quiet", "--no-tags", remote, spec)
            why = (done.stderr or done.stdout).strip() if done.returncode else ""
        except GitUnavailableError as e:
            done, why = None, str(e)
        if done is None or done.returncode:
            raise EpicError(
                f"cannot fetch the branch that holds the charts: {why or 'git failed'}; "
                "--no-fetch reads them as last fetched"
            )
    return view


@dataclass(frozen=True)
class Landed:
    """Every chart that landed, live and closed, by slug; which are closed; and the closed ones
    that cannot be read, with why (a target only, so only the rows aimed at it are unknown)."""

    texts: dict[str, str]
    closed: frozenset[str]
    unread: dict[str, str]

    def charts(
        self,
        specs: Callable[[], Iterable[SpecLink]] = tuple,
        unread: Callable[[], Iterable[UnreadSpec]] = tuple,
    ) -> Charts:
        """The input of `fr.epic.links`, with *specs* proving delivery; *unread*: the archived
        specs that cannot be read, any of which may deliver a target with no issue. Each is
        called at most once, when a judgement needs it (`charts_from`)."""
        files = {slug: (f"epic:{slug}", text) for slug, text in self.texts.items()}
        return charts_from(
            files,
            closed=lambda: self.closed,
            specs=specs,
            unread=self.unread,
            unread_specs=unread,
        )


def landed(root: Path, view: ArtifactView, *, at_ref_only: bool = False) -> Landed:
    """The charts at *view*: under `repo` the live and the archived ones, under quiet and
    stealth every chart of the epic root, the closed ones included. Which are closed also
    takes the reader's own epic root, unless *at_ref_only*: then only what landed at the ref."""
    if view.ref is None:  # `repo` with no remote branch to land on: the checkout is all there is
        layout = layout_for(root, read_only=True)
        live = layout.held("epic")
        old = layout.held("epic-archived") if layout.archives else {}
        texts = {slug: path.read_text(errors="surrogateescape") for slug, path in live.items()}
        unread: dict[str, str] = {}
        for slug, path in old.items():
            if slug in live:
                continue
            try:
                texts[slug] = path.read_text(errors="surrogateescape")
            except OSError as e:
                unread[slug] = str(e)
        return Landed(texts, frozenset({*(set(old) - set(live)), *closed(root)}), unread)
    try:
        texts = view.epics()
        archived: dict[str, str] = {}
        if not isinstance(view, PlacementView):
            archived = {
                k.removesuffix(".md"): t
                for k, t in view.files("epic-archived", branch="").items()
                if k.endswith(".md") and "/" not in k and k.removesuffix(".md") not in texts
            }
    except SettingsError as e:
        raise EpicError(f"cannot read the charts: {e}") from e
    shut = closed_at(view) if at_ref_only else closed(root)
    return Landed({**archived, **texts}, frozenset({*archived, *shut}), {})


def child_of(root: Path, issue: str, own: str | None, charts: Landed) -> EpicChild | None:
    """The epic child that *issue* is among the live *charts*, or `None` when every live chart
    was read and none lists it. *own*: the repository of the checkout, `<owner>/<repo>`."""
    if own is None:
        raise EpicError(f"cannot look up {issue}: origin does not identify a repository")
    wanted = _identity(issue, own)
    shown = f"{wanted[0]}#{wanted[1]}"
    if wanted[0] != own.lower():
        raise EpicError(
            f"{shown} is not in {own}, and an epic lists its own repository's issues: "
            f"look it up in a checkout of {wanted[0]}"
        )
    found: list[EpicChild] = []
    for slug, text in sorted(charts.texts.items()):
        if slug in charts.closed:
            continue  # a target only, never looked up for the issue
        try:
            epic = parse_text(text)
            parent = epic.issue is not None and _identity(epic.issue, own) == wanted
            found += [
                EpicChild(slug, epic, sub)
                for sub in epic.sub_features
                if sub.issue is not None and _identity(sub.issue, own) == wanted
            ]
        except EpicError as e:
            raise EpicError(
                f"cannot tell whether {shown} is an epic child: epic {slug}: {e}"
            ) from e
        if parent:
            raise EpicError(f"{shown} is the parent issue of epic {slug}: name one of its children")
    if len(found) > 1:
        raise EpicError(
            f"{shown} is listed by more than one epic child ({', '.join(c.key for c in found)}): "
            "correct the charts first"
        )
    return found[0] if found else None


@dataclass(frozen=True)
class Work:
    """What the specs that landed, and the checkout's own, say of one epic."""

    links: list[SpecLink]
    live: list[str]
    """The specs that name the child and are not delivered: work to resume."""
    others: list[SpecLink]
    """The specs that landed and name another chart: what delivers a target with no issue."""
    elsewhere: dict[str, str]
    """Those of `live` whose feature has not merged -> the branch it is on (quiet, stealth)."""
    unread: list[UnreadSpec]
    """Archived specs that cannot be read or whose key is malformed, so
    cannot prove a needed child delivered."""


def _named(path: Path, text: str) -> tuple[str, str] | str | None:
    try:
        return spec_epic(path, text)
    except EpicError:
        return "unreadable"


def _added_here(path: Path, ref: str, now: tuple[str, str] | str) -> bool:
    """Whether what the checkout's spec at *path* says of an epic (*now*, as `_named` gives it)
    is work of the checkout that has not landed: the spec said something else, or was not there,
    in the commit the checkout and *ref* have in common. A copy that is only behind *ref* adds
    nothing, whatever else was edited in it; nor does one outside the clone of *ref*."""
    try:
        base = git_answer(path.parent, "merge-base", ref, "HEAD")
        if base.returncode != 0:
            return False
        blob = f"{base.stdout.strip()}:./{path.name}"
        before = git_answer(path.parent, "show", blob, errors="surrogateescape")
    except GitUnavailableError as e:
        raise EpicError(f"cannot tell whether {path} has landed: {e}") from e
    return before.returncode != 0 or _named(path, before.stdout) != now


def work_on(root: Path, child: EpicChild, view: ArtifactView) -> Work:
    """The work on *child*'s epic. What landed counts, and the live work the checkout adds to it
    (`_added_here`), never a copy that the ref has since removed or changed. Only what landed
    proves a child delivered.
    A live spec that cannot be read may name the child, so it is refused."""
    layout = layout_for(root, read_only=True)
    here = read_specs(root)
    try:
        there = landed_specs(view) if view.ref is not None else Specs([], [], [])
        features = [*layout.features()]
        if isinstance(view, PlacementView):
            features += view.layout().features()
    except SettingsError as e:
        raise EpicError(f"cannot read the specs: {e}") from e

    def added(path: Path, now: tuple[str, str] | str) -> bool:
        return view.ref is None or _added_here(path, view.ref, now)

    unread = [*there.unread, *there.malformed]
    unread += [u for u in (*here.unread, *here.malformed) if added(u.path, "unreadable")]
    for spec in unread:
        if not spec.archived:
            raise EpicError(
                f"cannot tell whether {child.key} is started: spec {spec.name}: {spec.why}"
            )
    named = [(link.path.name, link) for link in there.links if link.epic == child.slug]
    for link in here.links:
        if link.epic != child.slug or (link.archived and view.ref is not None):
            continue  # an archive that has not landed proves nothing
        if added(link.path, (link.epic, link.sub_feature)):
            named.append((spec_name(layout, link.path), link))
    links = [link for _, link in named]
    of_child = [(name, link.archived) for name, link in named if link.sub_feature == child.sub.id]
    done = {name for name, archived in of_child if archived}
    live = sorted({name for name, _ in of_child} - done)
    merged = {f.id for f in features if f.records}
    elsewhere = {
        f.id: f.branch for f in features if f.id in live and f.id not in merged and f.branch
    }
    others = [s for s in (there if view.ref is not None else here).links if s.epic != child.slug]
    return Work(links, live, others, elsewhere, unread)


def judged_offline(root: Path, child: EpicChild) -> bool:
    """Whether *child*'s readiness is judged without the forge: under stealth, for a chart with
    a parent issue, whose online check would need a public index."""
    return child.epic.issue is not None and paths.outside_repo(root) == paths.STEALTH


def run_intake(
    root: Path, number: int, branch: str | None = None, *, fetch: bool = True
) -> tuple[str, str]:
    """(why a run on *branch* may not start on issue *number*, or `""`; what its driver must
    know, or `""`). Both are empty for an issue that is no epic child. Under stealth, a chart
    with a parent issue is judged offline, as `fr epic check --ready` is there."""
    from fr._hosts import origin_slug
    from fr.hostclient import client_for

    own = origin_slug(root)
    try:
        view = landed_view(root, fetch=fetch)
        charts = landed(root, view)
        child = child_of(root, f"#{number}", own, charts)
        if child is None:
            return "", ""
        issues: IssueStates = (
            OfflineIssues()
            if judged_offline(root, child)
            else ForgeIssues(own, lambda: client_for(root))
        )
        work = work_on(root, child, view)
        reasons = ready(child.epic, child.sub.id, work.links, issues)
        reasons += held(
            charts.charts(lambda: [*work.others, *work.links], lambda: work.unread),
            child.slug,
            child.sub.id,
            issues,
        )
    except (EpicError, SettingsError) as e:
        return str(e), ""
    where = f"#{number} is epic child {child.key}"
    if reasons:
        reasons += [f"cannot read archived spec {u.name}: {u.why}" for u in work.unread]
        return f"{where}, which is not ready to start: {'; '.join(reasons)}", ""
    if work.elsewhere and branch not in work.elsewhere.values():
        going = ", ".join(f"{spec} on branch {on}" for spec, on in work.elsewhere.items())
        return f"{where}, which is already started: resume {going}", ""
    resume = f"; already started, resume {', '.join(work.live)}" if work.live else ""
    return "", f"{where}: put `epic: {child.key}` in its spec's front matter{resume}"
