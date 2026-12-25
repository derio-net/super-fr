"""Which epic child an issue is, asked before a run or a question starts (gh#2170).

A request often names an issue number alone. The chart that lists the issue says which child it
is, so it is looked up in every live chart as it LANDED: at the fetched tip of the branch that
holds epics (the default branch under `repo`, the placement branch under quiet and stealth), not
in a checkout that may be behind it or hold an unreviewed edit. A chart that cannot be read, or an
issue that two rows name, is an `EpicError`: "not a child" is said only when every chart was read.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.layout import layout_for
from fr.epic.model import Epic, EpicError, SubFeature, parse_epic
from fr.epic.ready import IssueStates, OfflineIssues, State, ready
from fr.epic.speclink import spec_name, specs_naming
from fr.ghclient import GhClient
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


def _landed_charts(root: Path) -> dict[str, str]:
    """Slug -> text of every live epic that landed."""
    from fr.artifacts.view import view_for
    from fr.epic.root import closed

    view = view_for(root)
    if view.ref is None:  # `repo` with no remote branch to land on: the checkout is all there is
        held = layout_for(root, read_only=True).held("epic")
        return {slug: path.read_text() for slug, path in held.items()}
    try:
        charts = view.epics()
    except SettingsError as e:
        raise EpicError(f"cannot read the charts: {e}") from e
    shut = closed(root)
    return {slug: text for slug, text in charts.items() if slug not in shut}


def child_of(root: Path, issue: str, own: str | None) -> EpicChild | None:
    """The epic child that *issue* is, or `None` when every live chart was read and none lists
    it. *own*: the repository of the checkout, `<owner>/<repo>`."""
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
    for slug, text in sorted(_landed_charts(root).items()):
        try:
            epic = parse_epic(text)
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


def started(root: Path, child: EpicChild) -> list[str]:
    """The live specs that already name *child*: work to resume, never to start again."""
    layout = layout_for(root, read_only=True)
    return [
        spec_name(layout, link.path)
        for link in specs_naming(root, child.slug)
        if link.sub_feature == child.sub.id and not link.archived
    ]


def run_intake(root: Path, number: int) -> tuple[str, str]:
    """(why a run may not start on issue *number*, or `""`; what its driver must know, or
    `""`). Both are empty for an issue that is no epic child. Under stealth, a chart with a
    parent issue is judged offline, as `fr epic check --ready` is there."""
    from fr._hosts import origin_slug
    from fr.hostclient import client_for

    own = origin_slug(root)
    try:
        child = child_of(root, f"#{number}", own)
        if child is None:
            return "", ""
        offline = child.epic.issue is not None and paths.outside_repo(root) == paths.STEALTH
        issues: IssueStates = (
            OfflineIssues() if offline else ForgeIssues(own, lambda: client_for(root))
        )
        reasons = ready(child.epic, child.sub.id, specs_naming(root, child.slug), issues)
        specs = started(root, child)
    except (EpicError, SettingsError) as e:
        return str(e), ""
    where = f"#{number} is epic child {child.key}"
    if reasons:
        return f"{where}, which is not ready to start: {'; '.join(reasons)}", ""
    resume = f"; already started, resume {', '.join(specs)}" if specs else ""
    return "", f"{where}: put `epic: {child.key}` in its spec's front matter{resume}"
