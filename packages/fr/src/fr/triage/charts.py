"""The scope's charts as they landed (spec 2027-01-batch-roadmap-priority R18).

Each scope repo's charts are read from the clone the command or the driver already uses, at the
last fetched commit of the branch that holds them (the placement branch, or the default branch
under `repo`, where an archived chart is a closed one), with the readers `fr epic child` uses:
`fr.epic.intake.landed_view(fetch=False)`, `landed` and `Landed.charts`. Nothing is fetched and
nothing is written. A repo with no clone here, a branch that cannot be read and a chart that
cannot be parsed or whose name is no epic slug each carry their reason, in printable text, so
no reader takes them for "no chart".

The specs at the same tip (`fr.epic.speclink.landed_specs`), which deliver a sub-feature with no
issue, are read once and only when a judgement asks for them (spec
2027-01-batch-roadmap-lifecycle R1). When they cannot be read, the read gives no spec and one
unread archived spec with the cause, so such a sub-feature is unknown and the page is written.

A read is kept per (clone, tip) for the life of the process: a driver's pass whose branch did
not move reads no chart again.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from fr.artifacts.layout import repo_rels
from fr.artifacts.view import ArtifactView, _cat, _ls
from fr.epic.create import check_slug
from fr.epic.intake import Landed, landed, landed_view
from fr.epic.links import Charts
from fr.epic.model import EpicError
from fr.epic.speclink import SpecLink, Specs, UnreadSpec, landed_specs
from fr.git import GitUnavailableError
from fr.placement.merged import default_ref
from fr.placement.view import PlacementView
from fr.settings import SettingsError
from fr.triage.gitseam import Checkout, GitError, NotAClone, git
from fr.triage.model import Facts

NO_CLONE = "no clone of it here"


@dataclass(frozen=True)
class RepoCharts:
    """One repo's charts, or why they were not read."""

    charts: Charts | None = None
    committed_at: str | None = None
    """The commit date of the tip they were read at, ISO 8601."""
    unread: str | None = None
    """Why the repo's charts were not read; None when they were."""


_READ: dict[tuple[Path, str], RepoCharts] = {}


def forget() -> None:
    """Drop every kept read."""
    _READ.clear()


def _named(found: Landed) -> Landed:
    """*found* with each chart whose name is no epic slug unread, under a printable name: a git
    path holds any bytes, and no page could be written with them."""
    texts, unread = dict(found.texts), dict(found.unread)
    for slug in found.texts.keys() | found.unread.keys():
        try:
            check_slug(slug)
        except EpicError as e:
            texts.pop(slug, None)
            unread.pop(slug, None)
            unread[ascii(slug)[1:-1]] = str(e)
    return replace(found, texts=texts, unread=unread)


def _whole(view: ArtifactView, tip: str, found: Landed) -> Landed:
    """*found* with each chart the tree at *tip* lists and git gave no text for unread: under
    `repo` the view leaves such a file out, which would read as no chart. The live file is the
    chart's, so an archived one of its name never stands in for it."""
    if isinstance(view, PlacementView):
        return found  # it refuses the read itself
    texts, unread = dict(found.texts), dict(found.unread)
    seen: set[str] = set()
    for base in (d for kind in ("epic", "epic-archived") for d in repo_rels(kind)):
        paths = {
            slug: path
            for path in _ls(view.repo, tip, base)
            if path.endswith(".md")
            and "/" not in (slug := path.removeprefix(f"{base}/").removesuffix(".md"))
            and slug not in seen
        }
        seen |= paths.keys()
        given = _cat(view.repo, tip, list(paths.values()))
        for slug, path in paths.items():
            if path not in given:
                texts.pop(slug, None)
                unread[slug] = f"git cannot read {path}"
    return replace(found, texts=texts, unread=unread)


class _Specs:
    """The specs at *view*'s tip (the commit it resolved once, the charts' own), read on the
    first ask: the links, and the archived specs that cannot be read or whose key is
    malformed."""

    def __init__(self, view: ArtifactView) -> None:
        self._view = view
        self._read: Specs | None = None

    def _specs(self) -> Specs:
        if self._read is None:
            try:
                self._read = landed_specs(self._view)
            except (
                EpicError, SettingsError, GitError, GitUnavailableError, OSError, UnicodeError,
            ) as e:  # fmt: skip
                why = str(e).encode("utf-8", "backslashreplace").decode()
                gone = UnreadSpec("the archived specs", f"they cannot be read: {why}", True, Path())
                self._read = Specs([], [], [gone])
        return self._read

    def links(self) -> list[SpecLink]:
        return self._specs().links

    def unread(self) -> list[UnreadSpec]:
        found = self._specs()
        return [u for u in (*found.unread, *found.malformed) if u.archived]


def _read(clone: Path) -> RepoCharts:
    if not clone.is_dir():
        return RepoCharts(unread=f"its clone {clone} is not there")
    try:
        view = landed_view(clone, fetch=False)
        if view.ref is None:
            why = default_ref(clone)[1] or "no branch holds its charts"
            return RepoCharts(unread=f"no fetched branch holds its charts: {why}")
        tip = view.tip()
        key = (clone.resolve(), tip)
        if key not in _READ:
            at = git(["show", "-s", "--format=%cI", tip], view.repo).strip()
            found = _whole(view, tip, landed(clone, view, at_ref_only=True))
            specs = _Specs(view)
            _READ[key] = RepoCharts(_named(found).charts(specs.links, specs.unread), at)
        return _READ[key]
    except (EpicError, SettingsError, GitError, GitUnavailableError, OSError, UnicodeError) as e:
        why = str(e).encode("utf-8", "backslashreplace").decode()  # a file's name can be in it
        return RepoCharts(unread=f"its charts cannot be read: {why}")


def read_charts(facts: Facts, checkouts: Mapping[str, Path | None] | None) -> dict[str, RepoCharts]:
    """Every scope repo's charts, by OWNER/REPO. *checkouts* names the clones a driver uses (by
    repo, as `board_reads` takes them); a hand-run command (None) reads the clone it runs in
    when its origin is a repo of the scope."""
    clones: dict[str, Path] = {}
    none = NO_CLONE
    if checkouts is None:
        try:
            found = Checkout.here(facts.repos)
        except NotAClone:
            found = None
        except (GitError, OSError, UnicodeError) as e:  # its directory gone, a name not UTF-8
            found, none = None, f"{NO_CLONE} (the clone this command runs in cannot be read: {e})"
        if found is not None:
            clones[found[0]] = found[1].path
    else:
        for repo in facts.repos:
            path = checkouts.get(repo.lower()) or checkouts.get(repo)
            if path is not None:
                clones[repo] = path
    return {
        repo: _read(clones[repo]) if repo in clones else RepoCharts(unread=none)
        for repo in facts.repos
    }
