"""Placement and forge I/O for the epic index. No forge mutation runs in a git retry."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fr import _hosts
from fr._urls import ISSUE_URL_RE
from fr.artifacts import paths
from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.layout import layout_for
from fr.artifacts.view import _git as _git_bytes
from fr.artifacts.view import _objects, view_for
from fr.epic import links
from fr.epic import root as epic_root
from fr.epic.check import Problem, check_epic, check_published, checkout_charts, locate_epic
from fr.epic.guards import read_issue_record
from fr.epic.index import Behind, find_index, patch_index, render_index
from fr.epic.intake import landed
from fr.epic.model import EPIC_REF_RE, Epic, EpicError, parse_epic
from fr.epic.publication import (
    AttachLink,
    BranchState,
    CreateIssue,
    FallbackParentLine,
    IssueEvidence,
    PublicationPlan,
    SaveIssue,
    UpdateIndex,
    creation_marker,
    fallback_missing,
    fill_issue_ref,
    plan_publication,
)
from fr.ghclient import (
    GhClient,
    ListingCapped,
    PublicationProject,
    UnsupportedForgeOperation,
    declares_unsupported,
    forge_failure_kind,
)
from fr.git import GitUnavailableError, ci_default_branch, git_answer, remote_default_ref
from fr.hostclient import FORGE_ERRORS
from fr.issue_relations import IssueState, NativeSnapshot, QualifiedIssue
from fr.placement.refhistory import whole
from fr.settings import SettingsError, require_forge

ERRORS: tuple[type[Exception], ...] = (
    *FORGE_ERRORS,
    ListingCapped,
    UnsupportedForgeOperation,
    GitUnavailableError,
    ValueError,
    OSError,
    SettingsError,
)
SCAN_LIMIT = 10_000
Report = Callable[[str], None]


def _git(root: Path, *args: str) -> str:
    done = git_answer(root, *args)
    if done.returncode:
        raise EpicError(f"git {args[0]} failed: {done.stderr.strip() or done.returncode}")
    return done.stdout


def _at_ref(root: Path, ref: str, rel: str) -> str | None:
    # A successful empty listing, not a failed `show`, proves absence.
    entry = _git(root, "ls-tree", ref, "--", rel)
    if not entry:
        return None
    if not entry.startswith("100"):
        raise EpicError(f"not a regular epic file at {ref}:{rel}")
    return _git(root, "cat-file", "blob", entry.split()[2])


def _default(root: Path) -> str:
    ref = remote_default_ref(root)
    if not isinstance(ref, str) or not ref.startswith("origin/"):
        raise EpicError("cannot determine the product's remote default branch")
    return ref.removeprefix("origin/")


class ChartReads:
    """The charts one command reads, each built once and only when first asked: as the checkout
    holds them (`at(None)`) or at a ref (`at(ref)`): the fetched `fr` branch under quiet, the
    remote default branch under `repo`. Under quiet `fr` is fetched once (`fetched`), before
    any chart at its tip is read. A chart at a ref serves what an index discloses, so its specs
    are not read."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._at: dict[str | None, links.Charts] = {}

    def at(self, ref: str | None) -> links.Charts:
        if ref not in self._at:
            if ref is None:
                self._at[ref] = checkout_charts(self.root)
            else:
                self._at[ref] = landed(self.root, replace(view_for(self.root), ref=ref)).charts([])
        return self._at[ref]

    def disclosure(self, ref: str | None, epic: Epic, repo: str) -> Mapping[str, links.Disclosed]:
        """What an index of *epic* may say of the charts it names, as they are at *ref*; no
        chart is read for an epic that names none."""
        return links.disclosure(self.at(ref), epic, repo) if epic.relationships else {}

    @cached_property
    def fetched(self) -> str:
        """The tip of the `fr` branch, fetched once (quiet). A detached reader has a snapshot,
        not a placement worktree: fetch into the shared tracking ref through the product repo."""
        from fr.placement.quiet import QUIET_BRANCH

        reader = epic_root.Home(self.root, paths.epic_read_root(self.root), QUIET_BRANCH)
        return epic_root.fetch(reader)


@dataclass
class Source:
    root: Path
    slug: str
    placement: str
    repo: str
    web_base: str
    project: PublicationProject | None
    path: Path
    rel: str
    link: str
    text: str
    epic: Epic
    archived: bool
    reads: ChartReads
    peers: str | None = None
    """The ref the charts this one names are read at for its index: the fetched `fr` under
    quiet once online, else the checkout (`None`)."""
    tip: str = "HEAD"
    """The commit whose history holds this chart's saved versions."""
    authoritative: str | None = None

    @classmethod
    def read(
        cls,
        root: Path,
        slug: str,
        client: Callable[[], GhClient],
        *,
        online: bool,
        publishing: bool = False,
        reads: ChartReads | None = None,
    ) -> Source:
        """*reads*: the charts this command reads already, shared by each chart it reads."""
        reads = reads or ChartReads(root)
        placement = paths.outside_repo(root) or paths.REPO
        if placement == paths.STEALTH:
            raise EpicError("placement stealth: no public epic index")
        declared = _hosts.declared_host(root)
        repo, host = _hosts.origin_slug(root), declared or _hosts.origin_hostname(root)
        if not host or not repo or not re.fullmatch(r"[\w-][\w.-]*/[\w.-]+", repo, re.ASCII):
            raise EpicError("cannot determine an owner/repository from origin")
        if repo.split("/")[1] in (".", ".."):
            raise EpicError("invalid origin repository")
        repo = repo.lower()
        path, archived = locate_epic(root, slug)
        rel = layout_for(root, read_only=True).name_of(path)
        directory = path.parents[len(Path(rel).parts) - 1]
        if path.resolve() != directory.resolve() / rel:
            raise EpicError("cannot publish through a symbolic link")
        if placement == paths.QUIET:
            from fr.placement.quiet import QUIET_BRANCH

            branch = QUIET_BRANCH
        else:
            branch = _default(root)
        backend = _hosts.detect_backend(root)
        # Fallback adapters know the server's web URL, which need not share
        # either the scheme or the port of the git remote.
        project: PublicationProject | None = None
        web_base = f"https://{host}"
        if backend in ("gitlab", "gitea"):
            project = client().publication_project(repo)
            if not isinstance(project, PublicationProject):
                raise EpicError("unreadable publication project")
            base = re.fullmatch(r"(https?://([\w.-]+(?::[0-9]+)?))/(.+)", project.url, re.ASCII)
            if not base or base[3].lower() != repo or base[2].split(":")[0].lower() != host.lower():
                raise EpicError("unexpected forge project URL")
            web_base = base[1]
        # Closing archives the file, not the issue. Compare an archived
        # chart using the only link publication could have written.
        linked = (
            layout_for(root, read_only=True).rel("epic", slug)
            if archived and placement == paths.REPO
            else rel
        )
        link = _hosts.blob_link(host, repo, backend, quote(branch, safe="/"), linked)
        link = web_base + link.removeprefix(f"https://{host}")
        if backend == "gitea":
            link = link.replace("/src/commit/", "/src/branch/")
        text = path.read_bytes().decode()
        source = cls(
            root,
            slug,
            placement,
            repo,
            web_base,
            project,
            path,
            rel,
            link,
            text,
            parse_epic(text),
            archived,
            reads,
        )
        if online:
            if placement == paths.QUIET:
                source.tip = source.peers = at = reads.fetched
                reference = _at_ref(root, source.tip, rel)
                if reference is None:
                    raise EpicError(f"missing {rel} on the fetched {branch} branch")
                # a detached reader has no checkout that could hold a change
                if publishing and paths.live_space(root) is not None:
                    source.not_pending()
                if publishing and reference != text.replace("\r\n", "\n"):
                    raise EpicError("dirty or stale epic source on the fr branch")
                source.archived = slug in epic_root.closed(root)
            else:
                at = f"refs/remotes/origin/{branch}"
                reference = _at_ref(root, at, rel)
            if reference is not None:
                # what that ref publishes: its chart, and the charts it names at that ref
                epic = parse_epic(reference)
                source.authoritative = source.render(epic, reads.disclosure(at, epic, repo))
        return source

    def disclosure(self, epic: Epic | None = None) -> Mapping[str, links.Disclosed]:
        """What the index of *epic* (this chart by default) may say of the charts it names."""
        return self.reads.disclosure(self.peers, epic or self.epic, self.repo)

    def peers_committed(self) -> None:
        """Under `repo`, refuse while a chart whose issue numbers the index shows differs from
        HEAD: an index holding numbers no commit holds could never be verified again."""
        if self.placement != paths.REPO:
            return
        told = self.disclosure()
        charts = self.reads.at(self.peers)
        for row in self.epic.relationships:
            m = EPIC_REF_RE.match(row.target)
            if row.id not in told or m is None:
                continue
            file = charts.charts[m["slug"]].file
            text = (self.root / file).read_bytes().decode().replace("\r\n", "\n")
            if _at_ref(self.root, "HEAD", file) != text:
                raise EpicError(
                    f"commit {file} first; the index would show issue numbers of epic "
                    f"{m['slug']} that no commit holds"
                )

    def render(
        self, epic: Epic | None = None, disclosure: Mapping[str, links.Disclosed] | None = None
    ) -> str:
        """*epic* (this chart by default) as its index, with *disclosure* (what the charts it
        names hold now, by default)."""
        epic = epic or self.epic
        told = self.disclosure(epic) if disclosure is None else disclosure
        return render_index(epic, self.slug, self.link, repo=self.repo, disclosure=told)

    def superseded(self, issue_body: str) -> Behind | None:
        """The saved chart, this one or an earlier one, whose render is, byte for byte, the
        index in *issue_body*: fr published it and nobody edited it since. None when the index
        needs no such proof or has none.

        Each version renders with what the index itself discloses of other charts, when the
        charts still hold those numbers (`fr.epic.links.recorded`): an issue a related chart
        got since leaves the index behind, a number no chart holds is an edit.

        Only this version and the ones before it count, so an index from a newer or an
        unrelated branch is never one; of a closed chart, which is never published again, only
        this one. The render holds today's link, so an index published before the chart, the
        repository or its default branch was renamed refuses too. A history git cannot read
        whole raises: it proves nothing.
        """
        block = find_index(issue_body, self.slug)
        if block is None:
            return None
        body = block.body.replace("\r\n", "\n")
        if body in (self.render(), self.authoritative):
            return None
        published = {
            link.id: links.Disclosed(link.epic, link.child, link.issue)
            for link in block.data.links
            if link.epic is not None
        }

        def renders(epic: Epic) -> bool:
            told = (
                links.recorded(self.reads.at(self.peers), epic, published, self.repo)
                if published
                else published
            )
            return told is not None and self.render(epic, told) == body

        if renders(self.epic):
            return Behind()
        if self.archived:
            return None
        whole(self.root, "finding the last published version of an epic index")
        # Plumbing, so no `log.*` setting hides a version. `-m`: a merge that wrote its own
        # version shows it against each parent.
        commits = _git_bytes(self.root, ["rev-list", "--full-history", self.tip, "--", self.rel])
        log = _git_bytes(
            self.root,
            ["diff-tree", "--stdin", "--root", "-m", "-r", "--raw", "--no-renames", "--", self.rel],
            commits,
        )
        commit = ""
        versions: dict[str, str] = {}
        for line in log.decode("utf-8", "surrogateescape").splitlines():
            if not line.startswith(":"):
                commit = line or commit
                continue
            _, mode, _, blob, _ = line.split("\t")[0].split()
            if mode.startswith("100"):
                versions.setdefault(blob, commit)
        found = _objects(self.root, list(versions))
        unread: EpicError | None = None
        for (blob, commit), entry in zip(versions.items(), found, strict=True):
            if entry is None:
                raise EpicError(f"unreadable chart version {blob[:12]} of commit {commit[:12]}")
            try:
                epic = parse_epic(entry[2].decode().replace("\r\n", "\n"))
            except ValueError:
                continue  # never publishable, so never the published version
            try:
                if renders(epic):
                    return Behind(commit)
            except EpicError as e:
                unread = unread or e  # a chart this version names; another version may match
            except ValueError:
                continue
        if unread is not None:
            raise unread
        return None

    def validate(self) -> None:
        problems = check_epic(self.root, self.slug, path=self.path, charts=self.reads.at(None))
        if problems:
            raise EpicError("; ".join(p.message for p in problems))
        if self.archived:
            raise EpicError(f"closed epic: {self.slug}")

    def unchanged(self) -> None:
        """Refuse when the source is no longer the text this publication works from. Off repo
        that is the chart on the branch as last fetched, wherever it was read here."""
        if self.placement == paths.QUIET:
            now = _at_ref(self.root, paths.MEMORY_REF, self.rel)
            same = now == self.text.replace("\r\n", "\n")
        else:
            same = not self.path.is_symlink() and self.path.read_bytes().decode() == self.text
        if not same:
            raise EpicError("the epic source changed during publication; retry")

    def not_pending(self) -> None:
        """Refuse an unpublished change of this epic by name, before the chart is compared:
        that change is what makes it differ, and "stale" would not say so."""
        if (pending := epic_root.pending_on(self.root, self.slug)) is not None:
            raise EpicError(pending)

    def can_save(self, project: PublicationProject | None) -> None:
        default = _default(self.root)
        # origin/HEAD can still point at the old default after a rename.
        if not project or not project.default_branch or project.default_branch != default:
            raise EpicError("cannot verify the live default branch; fetch and update origin/HEAD")
        # remote_default_ref can also guess a conventional name. A guess
        # suffices for display, never to authorize a commit.
        head = git_answer(self.root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
        if not (
            (head.returncode == 0 and head.stdout.strip() == f"refs/remotes/origin/{default}")
            or (head.returncode == 1 and ci_default_branch(self.root) == default)
        ):
            raise EpicError("cannot verify the product default branch; set origin/HEAD first")
        branch = _git(self.root, "branch", "--show-current").strip()
        if not branch or branch == default:
            raise EpicError("cannot save issue IDs on a detached or default branch")
        if self.placement == paths.QUIET:
            self.not_pending()
        self.unchanged()
        if self.placement != paths.QUIET and (
            _at_ref(self.root, "HEAD", self.rel) != self.text.replace("\r\n", "\n")
            or _git(self.root, "status", "--porcelain", "--", self.rel)
        ):
            raise EpicError(f"commit {self.rel} first; cannot save IDs in a dirty epic")

    def save(self, role: str, identity: QualifiedIssue, project: PublicationProject) -> None:
        self.can_save(project)
        ref = str(identity) if role == "parent" else f"#{identity.number}"
        updated = fill_issue_ref(self.text, role, ref)
        message = f"chore(epic): record {self.slug} {role} ({identity})"
        if self.placement == paths.QUIET:

            def build(directory: Path) -> list[Path]:
                chart = layout_for(self.root).path("epic", self.slug)
                if not chart.is_relative_to(directory) or self.slug in epic_root.closed(self.root):
                    raise EpicError("epic placement changed or epic closed during publication")
                text = chart.read_bytes().decode() if chart.is_file() else None
                if text is None or text.replace("\r\n", "\n") != self.text.replace("\r\n", "\n"):
                    raise EpicError("the epic source changed during publication; retry")
                write_text_atomic(chart, updated)
                return [chart]

            if not epic_root.commit_epic(self.root, build, message, retry=True):
                raise EpicError(f"could not commit {identity}")
        else:
            write_text_atomic(self.path, updated)
            try:
                _git(self.root, "commit", "--only", "-qm", message, "--", self.rel)
            except EpicError, GitUnavailableError:
                # A post-commit hook may time out *after* HEAD advanced. Only
                # restore a rejected write, never a committed ID or a new edit.
                uncertain = f"cannot confirm commit of {identity}; inspect HEAD and {self.rel}"
                try:
                    committed = _at_ref(self.root, "HEAD", self.rel)
                except (EpicError, GitUnavailableError) as exc:
                    raise EpicError(uncertain) from exc
                if committed == self.text.replace("\r\n", "\n"):
                    if self.path.read_bytes() == updated.encode():
                        write_text_atomic(self.path, self.text)
                    raise
                if committed != updated.replace("\r\n", "\n"):
                    raise EpicError(uncertain) from None
                self.text = updated
                self.unchanged()
                raise EpicError(
                    f"committed {identity} despite git failure; inspect the commit and retry"
                ) from None
        self.text = updated
        self.epic = parse_epic(updated)


def render(root: Path, slug: str, client: Callable[[], GhClient]) -> str:
    source = Source.read(root, slug, client, online=False)
    source.validate()
    return source.render()


class Forge:
    def __init__(self, client: GhClient, source: Source) -> None:
        self.client = client
        self.repo = source.repo
        self.web_base = source.web_base
        self.project = source.project
        self.native = not declares_unsupported(client, "list_sub_issues")
        self.viewer = ""

    def authorize(self) -> None:
        self.viewer = self.client.authenticated_login().lower()
        project = self.project or self.client.publication_project(self.repo)
        if project.url.lower() != f"{self.web_base}/{self.repo}".lower():
            raise EpicError("unexpected forge project URL; check the origin and forge host")
        if not self.viewer or project.issues_enabled is not True:
            raise EpicError("forge issues are disabled or access cannot be determined")
        if not project.writable or (self.native and not self.writer(self.viewer)):
            raise EpicError(f"{self.viewer} needs write permission on {self.repo}")
        self.project = project

    def recheck_project(self) -> PublicationProject:
        """A scan or a create can outlive the default branch observed at preflight."""
        current = self.client.publication_project(self.repo)
        if current != self.project:
            raise EpicError("project access, URL or default branch changed; preview again")
        return current

    def writer(self, login: str) -> bool:
        return self.client.repo_permission(self.repo, login) in {"write", "maintain", "admin"}

    def number_from_url(self, url: str) -> int | None:
        scheme, _, host = self.web_base.partition("://")
        if not url.startswith(scheme + "://"):
            return None
        match = ISSUE_URL_RE.fullmatch("https" + url[len(scheme) :])
        if not match or match[1].lower() != host.lower() or match[2].lower() != self.repo:
            return None
        return int(match[3])

    def scan(self) -> dict[int, dict[str, Any]]:
        rows = self.client.scan_issue_bodies(self.repo, limit=SCAN_LIMIT)
        if not isinstance(rows, list) or len(rows) >= SCAN_LIMIT:
            raise EpicError("incomplete issue scan; reconcile missing IDs before publishing")
        found = {}
        for row in rows:
            number = row.get("number") if isinstance(row, dict) else None
            if (
                type(number) is not int
                or number < 1
                or number in found
                or not isinstance(row.get("body"), str)
                or row.get("pull_request") is not None
            ):
                raise EpicError("unreadable or duplicate issue in recovery scan")
            found[number] = row
        return found

    def record(self, identity: QualifiedIssue) -> dict[str, Any]:
        n = identity.number
        if self.native and self.client.ref_kind(self.repo, n) != "issue":
            raise EpicError(f"{identity} is not a readable issue")
        row = read_issue_record(self.client, self.repo, n)
        if self.native and self.number_from_url(str(row.get("url") or "")) != n:
            raise EpicError(f"unexpected issue URL for {identity}")
        return row

    def read(self, identity: QualifiedIssue, *, adoption: bool = False) -> IssueEvidence:
        row = self.record(identity)
        n = identity.number
        state = IssueState(str(row.get("state", "")).lower())
        if state is IssueState.UNKNOWN:
            raise EpicError(f"unknown issue state for {identity}")
        trusted = False
        if adoption:
            author = row.get("author")
            login = author.get("login") if isinstance(author, dict) else None
            if isinstance(login, str) and login:
                trusted = login.lower() == self.viewer or (self.native and self.writer(login))
        snap = NativeSnapshot(
            identity,
            state,
            self.client.list_sub_issues(self.repo, n) if self.native else None,
            self.client.parent_issue(self.repo, n) if self.native else None,
        )
        return IssueEvidence(snap, row["body"], False, trusted)

    def plan(self, source: Source) -> PublicationPlan:
        roles = {"parent": source.epic.issue, **{s.id: s.issue for s in source.epic.sub_features}}
        missing = None in roles.values()
        if missing:
            source.can_save(self.project)
            # Exercise each insertion and its reparse before creating anything.
            # The spelling, not the as-yet unknown number, determines editability.
            text = source.text
            for role, ref in roles.items():
                if ref is None:
                    text = fill_issue_ref(
                        text, role, f"{self.repo}#1" if role == "parent" else "#1"
                    )
        scan = self.scan() if missing else {}
        existing = {}
        recovery = {}
        for role, ref in roles.items():
            if ref:
                identity = QualifiedIssue.parse(ref, repo=self.repo)
                existing[identity] = self.read(identity)
            else:
                marker = creation_marker(self.repo, source.slug, role)
                recovery[role] = tuple(
                    self.read(QualifiedIssue(self.repo, n), adoption=True)
                    for n, row in scan.items()
                    if marker in row["body"]
                )
        revision = (
            source.superseded(
                existing[QualifiedIssue.parse(source.epic.issue, repo=self.repo)].body
            )
            if source.epic.issue
            else None
        )
        if (
            revision
            and revision.commit is not None
            and source.placement == paths.REPO
            and _at_ref(source.root, "HEAD", source.rel) != source.text.replace("\r\n", "\n")
        ):
            # An uncommitted version, once published, could never be verified again.
            raise EpicError(f"commit {source.rel} first; the index holds an older saved chart")
        plan = plan_publication(
            source.epic,
            source.slug,
            self.repo,
            existing=existing,
            recovery=recovery,
            file_link=source.link,
            disclosure=source.disclosure(),
            authoritative=source.authoritative,
            branch=BranchState.SAFE,
            placement=source.placement,
            writes_enabled=True,
            epic_closed=source.archived,
            source_ready=True,
            native_links=self.native,
            revision=revision,
        )
        if any(isinstance(action, UpdateIndex) for action in plan.actions):
            source.peers_committed()
        if self.native:
            # After planning, each recovery is unique or absent.
            parent = (
                existing[QualifiedIssue.parse(source.epic.issue, repo=self.repo)]
                if source.epic.issue
                else next(iter(recovery["parent"]), None)
            )
            ancestor = parent.native.parent if parent else None
            if ancestor is not None:
                visited = set(existing)
                visited.update(r.native.identity for hits in recovery.values() for r in hits)
                while ancestor is not None:
                    if ancestor in visited:
                        raise EpicError(f"native parent cycle through {ancestor}")
                    visited.add(ancestor)
                    ancestor = self.client.parent_issue(ancestor.repo, ancestor.number)
        return plan


def online_check(
    root: Path, slug: str, client: Callable[[], GhClient], reads: ChartReads | None = None
) -> tuple[list[Problem], list[str]]:
    """*reads*: the charts the command reads already, shared by every chart it checks."""
    adapter = client()
    source = Source.read(root, slug, lambda: adapter, online=True, reads=reads)
    checkout = source.render()
    parent = QualifiedIssue.parse(source.epic.issue or "", repo=source.repo)
    evidence = Forge(adapter, source).read(parent)
    return check_published(
        source.epic,
        slug,
        checkout,
        source.authoritative,
        evidence.body,
        evidence.native,
        revision=source.superseded(evidence.body),
        closed=source.archived,
    )


def _preview(plan: PublicationPlan, report: Report) -> None:
    report("Warning: abandoning a PR does not undo publication.")
    if plan.unchecked:
        report("native links unchecked: this forge has no sub-issues")
    for child in plan.extra_children:
        report(f"extra child: {child} (leave linked)")
    for action in plan.actions:
        match action:
            case CreateIssue(role):
                report(f"create {role} issue and commit its ID")
            case SaveIssue(role, identity):
                report(f"recover {role} {identity} and commit its ID")
            case AttachLink(role):
                report(f"attach {role} to parent")
            case FallbackParentLine(role):
                report(f"ensure Part of <parent> in {role}")
            case UpdateIndex(initialize, revision=revision):
                was = f" (it {revision.why})" if revision else ""
                report("initialize parent index" if initialize else f"update parent index{was}")
    if not plan.actions:
        report("already published; nothing to change")


def _create(source: Source, forge: Forge, action: CreateIssue, report: Report) -> QualifiedIssue:
    role = action.role
    title = source.epic.title or source.slug
    body = action.marker
    if role != "parent":
        sf = next(sf for sf in source.epic.sub_features if sf.id == role)
        title = f"{title}: {role} {sf.slug}"
        body += f"\n\n{sf.builds}"
        if not forge.native:
            parent = QualifiedIssue.parse(source.epic.issue or "", repo=source.repo)
            if fallback_missing(body, parent):
                body += f"\n\nPart of {parent}"
    try:
        url = forge.client.create_issue(source.repo, title=title, body=body, labels=frozenset())
    except ERRORS as exc:
        raise EpicError(
            f"uncertain create of {role} ({forge_failure_kind(exc)}); "
            f"reconcile {action.marker} before retry"
        ) from exc
    number = forge.number_from_url(url.strip())
    if not number:
        raise EpicError(f"uncertain create of {role}; reconcile {action.marker} before retry")
    identity = QualifiedIssue(source.repo, number)
    report(f"created {role} {identity}")
    return identity


def _apply(source: Source, forge: Forge, plan: PublicationPlan, report: Report) -> None:
    for action in plan.actions:
        source.unchanged()
        if isinstance(action, (CreateIssue, SaveIssue)):
            if isinstance(action, CreateIssue):
                source.can_save(forge.recheck_project())
                identity = _create(source, forge, action, report)
            else:
                identity = action.identity
                report(f"recovered {action.role} {identity}")
            source.save(action.role, identity, forge.recheck_project())
            report(f"committed {identity}")
            continue
        parent = QualifiedIssue.parse(source.epic.issue or "", repo=source.repo)
        if isinstance(action, UpdateIndex):
            fresh = forge.record(parent)["body"]
            # Adding IDs changed the checkout render. Only the exact span approved
            # at preflight can still be replaced; surrounding edits are retained.
            approved = action.observed.replace("\r\n", "\n") if action.observed else None
            edited = patch_index(
                fresh,
                source.slug,
                source.render(),
                observed=action.observed,
                authoritative=approved,
            )
            if edited == fresh:
                continue
            target = parent
        else:
            sf = next(sf for sf in source.epic.sub_features if sf.id == action.role)
            target = QualifiedIssue.parse(sf.issue or "", repo=source.repo)
            if isinstance(action, AttachLink):
                forge.client.attach_sub_issue(parent, target)
                continue
            fresh = forge.record(target)["body"]
            if not fallback_missing(fresh, parent):
                continue
            edited = (fresh + "\n\n" if fresh else "") + f"Part of {parent}"
        try:
            forge.client.edit_issue_body(target.repo, target.number, edited)
        except ERRORS as exc:
            raise EpicError(
                f"uncertain update of {target} ({forge_failure_kind(exc)}); "
                "check the issue and preview again"
            ) from exc
    source.unchanged()
    if forge.plan(source).actions:
        raise EpicError("publication verification failed; reconcile the index and links, retry")


def _parent_alone(source: Source) -> None:
    """Refuse a chart with a child, on every invocation: an approval of a parent alone can
    never create a child issue, also when one was added after the preview."""
    if children := [sf.id for sf in source.epic.sub_features]:
        raise EpicError(
            f"--parent-only refuses {source.slug}: it has sub-features ({', '.join(children)}); "
            f"preview `fr epic publish {source.slug}` to publish the parent and its children"
        )


def publish(
    root: Path,
    slug: str,
    client: Callable[[], GhClient],
    *,
    yes: bool,
    report: Report,
    parent_only: bool = False,
) -> None:
    """*parent_only*: publish the tracking parent of a chart with no child, and refuse one
    that has any (spec 2026-12-batch-epic-relationships R14)."""
    if paths.outside_repo(root) == paths.STEALTH:
        raise EpicError("placement stealth: refusing epic publication")
    require_forge(root, "issues")
    adapter = client()
    source = Source.read(root, slug, lambda: adapter, online=True, publishing=True)
    if parent_only:
        _parent_alone(source)
    source.validate()
    find_index(source.render(), slug)  # The generated payload must pass the reader before writes.
    forge = Forge(adapter, source)
    forge.authorize()
    plan = forge.plan(source)
    _preview(plan, report)
    if not yes:
        report("preview; run again with --yes to publish")
    elif plan.actions:
        _apply(source, forge, plan, report)
        report(f"published {slug}: {source.epic.issue}")
