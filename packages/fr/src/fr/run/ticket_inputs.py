"""Logical, content-addressed inputs for one unit. No checkout path goes on the wire."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from fr._hosts import redact_url
from fr.artifacts.layout import Layout, held_here
from fr.artifacts.view import ArtifactView, view_for
from fr.git import GitUnavailableError, git_answer
from fr.run.code_tree import code_tree
from fr.run.model import RunState, RunStateError, Ticket, dump_run_state, read_from, workflow_schema
from fr.run.ticket_source import TicketSource
from fr.settings import SettingsError
from fr.workflow.artifacts import REPO_TRACKED_ARTIFACTS


def cause(exc: BaseException, *roots: Path) -> str:
    """*exc*'s text, for a blocker a unit exports off this host: each of *roots* (a checkout,
    an artifact root) shown as `<checkout>`, the rest made safe (`fr.reason_text`)."""
    from fr.reason_text import safe_reason

    text = str(exc)
    for root in roots:
        text = text.replace(str(root), "<checkout>")
    return safe_reason(text)


def content_digest(data: bytes | str) -> str:
    """The one content digest a run's records pin, publish and compare: the sha256 of *data*
    (a str as its UTF-8 bytes), in hex. Each caller owns which bytes it covers."""
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def digest(value: Any) -> str:
    """*value*'s canonical (sorted, compact) JSON, digested."""
    return content_digest(json.dumps(value, sort_keys=True, separators=(",", ":")))


def pinned_digest(kind: str, name: str, data: bytes | str) -> str:
    """The digest a ticket pins the file *name* of the layout kind *kind* by: its content with
    the stamp at one fixed version (`fr.artifacts.registry.as_pinned`), so that a stamp-only
    migration moves no input of a held unit."""
    from fr.artifacts.registry import as_pinned

    try:
        text = data.decode() if isinstance(data, bytes) else data
    except UnicodeDecodeError:
        return content_digest(data)
    return content_digest(as_pinned(kind, name, text))


def revision(
    kind: str,
    path: Path,
    writes: Mapping[Path, str | None] | None = None,
    *,
    exclude: Path | None = None,
    stamped: bool = False,
) -> str:
    """The digest of the input at *path*, a file or a folder of the layout kind *kind*, with
    *writes* laid over what is on disk. *stamped*: of its bytes as they are, stamp included."""

    def one(file: Path, data: bytes | str) -> str:
        if stamped:
            return content_digest(data)
        inside = file.name if file == path else file.relative_to(path).as_posix()
        return pinned_digest(kind, inside, data)

    if path.is_symlink():
        raise RunStateError("linked input")
    if writes and path in writes:
        text = writes[path]
        if text is None:
            raise RunStateError("an input cannot be deleted")
        return one(path, text)
    if path.is_file():
        return one(path, path.read_bytes())
    if not path.is_dir():
        raise RunStateError("missing input")
    files = {}
    for child in path.rglob("*"):
        if child.is_symlink():
            raise RunStateError("linked input")
        if child != exclude and child.is_file():
            files[child.relative_to(path).as_posix()] = one(child, child.read_bytes())
    if writes:
        for target, text in writes.items():
            if target != exclude and target.is_relative_to(path):
                name = target.relative_to(path).as_posix()
                if text is None:
                    files.pop(name, None)
                else:
                    files[name] = one(target, text)
    if not files:
        raise RunStateError("empty input")
    return digest(files)


@dataclass(frozen=True)
class Input:
    kind: str
    name: str
    path: Path
    revision: str
    exclude: Path | None = None

    def read(self, writes: Mapping[Path, str | None] | None = None) -> str:
        return revision(self.kind, self.path, writes, exclude=self.exclude)

    def same(self, pinned: str | None) -> bool:
        """Whether *pinned* is this input: its `revision`, or the digest of its very bytes,
        which a ticket issued over a stamp older than the fixed one holds."""
        return pinned == self.revision or (
            pinned is not None
            and self.kind != "followup"
            and pinned == revision(self.kind, self.path, exclude=self.exclude, stamped=True)
        )

    def matches(self, view: ArtifactView, tip: str, branch: str) -> bool:
        if self.kind == "plan":
            files = view.files("plan", branch=branch, commit=tip, below=self.name)
            return (
                digest(
                    {
                        inside: pinned_digest("plan", inside, text)
                        for name, text in files.items()
                        for inside in (name.partition("/")[2],)
                    }
                )
                == self.revision
            )
        name = self.path.name if view.placement == "repo" else f"{self.name}{self.path.suffix}"
        kind = "run" if self.kind == "followup" and view.placement == "repo" else self.kind
        text = view.show(kind, name, branch=branch, commit=tip)
        return text is not None and pinned_digest(self.kind, name, text) == self.revision


def artifact(layout: Layout, name: str, value: str, *, legacy: bool) -> Input:
    kind = "journal-debug" if name == "debug" else name
    path = layout.emitted(value)
    if name == "debug" and not legacy:
        from fr.artifacts.clean_layout import unlinked

        unlinked(layout.root, path)
    if path.is_symlink() or not path.resolve().is_relative_to(layout.root.resolve()):
        raise RunStateError(f"unowned {name}")
    identity = layout.id_of(path)
    if not identity or identity[0] != kind or held_here(layout, kind).get(identity[1]) != path:
        if not (legacy and layout.archives):
            raise RunStateError(f"unowned {name}")
        return Input(kind, digest(value), path, revision(kind, path))
    exclude = layout.path("journal-plans", identity[1]) if kind == "plan" else None
    return Input(kind, identity[1], path, revision(kind, path, exclude=exclude), exclude)


def _journal(layout: Layout, scope: str, value: str) -> Input:
    from fr.journal.model import journal_kinds, spec_journal_slug

    source = artifact(layout, scope, value, legacy=False)
    if scope == "debug":
        return source
    kind = journal_kinds(scope)[0]
    slug = spec_journal_slug(source.name) if scope == "spec" else source.name
    path = layout.path(kind, slug)
    if held_here(layout, kind).get(slug) != path:
        raise RunStateError(f"unowned journal:{scope}")
    return Input(kind, slug, path, revision(kind, path))


@dataclass(frozen=True)
class Drift:
    """How the inputs read now differ from what a ticket was issued over. The one comparison
    a decision, a transition, a return and a gate refresh make: *problems*, inputs that could
    not be read; *source*, another placement, feature or logical input identity; *product*,
    other product code; *inputs*, each input whose revision moved, `name (old -> new)`."""

    problems: tuple[str, ...]
    source: bool
    product: bool
    inputs: tuple[str, ...]

    def __bool__(self) -> bool:
        return bool(self.problems or self.source or self.product or self.inputs)

    def reason(self) -> str:
        """Each difference, named, for the refusal that holds on it. An input that could not
        be read is said as unreadable first: its revision then reads as moved to `none`."""
        parts = [f"unreadable: {', '.join(self.problems)}"] if self.problems else []
        if self.source:
            parts.append("placement, feature or logical input identity changed")
        if self.product:
            parts.append("product code changed")
        if self.inputs:
            parts.append(f"moved: {', '.join(self.inputs)}")
        return "; ".join(parts)


@dataclass(frozen=True)
class Inputs:
    layout: Layout
    repo: str
    feature: str
    head: str
    tree: str
    revisions: dict[str, str]
    files: dict[str, Input]
    problems: tuple[str, ...]
    misplaced: tuple[str, ...] = ()
    """Those of *problems* that are about the checkout read from, and no input."""

    def references(self) -> dict[str, str]:
        return {k: f"{k}:{v.name}" for k, v in self.files.items()}

    def moved(self, want: Mapping[str, str]) -> tuple[str, ...]:
        """Each input whose revision differs from the pinned one in *want*, as
        `name (old -> new)`."""
        have = self.revisions
        return tuple(
            f"{n} ({(want.get(n) or 'none')[:12]} -> {(have.get(n) or 'none')[:12]})"
            for n in sorted(want.keys() | have.keys())
            if want.get(n) != have.get(n)
            and not (n in self.files and self.files[n].same(want.get(n)))
        )

    def same_source(self, ticket: Ticket) -> bool:
        return (ticket.space, ticket.repo, ticket.feature) == (
            self.layout.placement,
            self.repo,
            self.feature,
        ) and ticket.references == self.references()

    def product_changed(self, ticket: Ticket) -> bool:
        return ticket.product_changed(self.tree)

    def drift(self, ticket: Ticket, expected: Mapping[str, str] | None = None) -> Drift:
        """This read against *ticket*, whose inputs are *expected* (default: as issued)."""
        want = ticket.expected_inputs if expected is None else expected
        return Drift(
            self.problems,
            not self.same_source(ticket),
            self.product_changed(ticket),
            self.moved(want),
        )

    def publication(
        self, source: TicketSource, state: RunState, ticket: Ticket | None
    ) -> dict[str, Any]:
        """The fetched feature branch for product, not origin/HEAD. Placement is separate."""
        root = source.root
        branch = f"refs/remotes/origin/{state.branch}"
        result: dict[str, Any] = {
            "remote_ready": False,
            "placement_commit": None,
            "product_reachable": False,
            "publication": "local only",
        }
        if source.on_origin(state.branch) is False:
            return {**result, "publication": "product branch not on the origin"}
        if source.published is not None:
            return self._published(source, state, ticket, result)
        try:
            remote = git_answer(root, "rev-parse", "--verify", "--quiet", f"{branch}^{{commit}}")
            product = remote.stdout.strip() if not remote.returncode else None
            head = ticket.product_head if ticket else self.head
            result["product_reachable"] = bool(
                product
                and product == self.head
                and (
                    head == product
                    or git_answer(root, "merge-base", "--is-ancestor", head, product).returncode
                    == 0
                )
            )
            if self.layout.archives:
                if not product:
                    return result
                view = ArtifactView("repo", root, branch, "")
                tip = product
            else:
                view = source.view or view_for(root)
                tip = view.tip()
            result["placement_commit"] = tip
            fid = view.feature_of(state.branch, commit=tip)
            if fid != ("" if self.layout.archives else self.feature):
                return {**result, "publication": "feature not published"}
            if why := self._unpushed(view, tip, state, fid, dump_run_state(state)):
                return {**result, "publication": why}
            for name, entry in self.files.items():
                if not entry.matches(view, tip, state.branch):
                    return {**result, "publication": f"{name} not published"}
            if result["product_reachable"] and not self.problems:
                result.update(remote_ready=True, publication="published")
        except (SettingsError, GitUnavailableError, OSError, UnicodeError) as exc:
            source.failed.append(exc)
            why = cause(exc, root, self.layout.root)
            result["publication"] = f"unreadable placement or product ref: {why}"
        return result

    def _unpushed(
        self, view: ArtifactView, tip: str, state: RunState, feature: str, text: str
    ) -> str | None:
        """Why *text* is not the run's cursor in *feature* at the commit *tip* of *view*; None
        when it is."""
        identity = self.layout.id_of(self.layout.path("run", state.run))
        if identity is None or not view.names_run(
            identity[1], state.run, feature=feature, commit=tip
        ):
            return "unverified cursor owner"
        pushed = view.show("run", f"{identity[1]}.yaml", branch=state.branch, commit=tip)
        return None if pushed == text else "cursor not published"

    def delivered(self, source: TicketSource, state: RunState) -> TicketSource | None:
        """*source* as a checkout of the run's own branch and feature, when the finished cursor
        *state* was read from is, byte for byte, the pushed one of the feature it is filed
        under. None when it is not, when it changed since it was read, when no feature holds
        it, or when it was recorded after a merge."""
        from fr.artifacts.clean_layout import clean_over
        from fr.placement.view import PlacementView

        root, layout = source.root, self.layout
        path = layout.path("run", state.run)
        feature, theirs = "", layout
        views: list[ArtifactView] = [source.view or view_for(root)]
        if layout.archives:
            branch = f"refs/remotes/origin/{state.branch}"
            views.insert(0, ArtifactView("repo", root, branch, ""))
        else:
            home = layout.home_of(path)
            if home is None or home.after_merge:
                return None
            feature = home.feature
            theirs = clean_over(layout.root, layout.placement, feature, product=root)
            views = [v.of_feature(feature) for v in views if isinstance(v, PlacementView)]
        for view in views:
            try:
                text = path.read_bytes().decode("utf-8", "surrogateescape")
                if not read_from(state, text):
                    return None
                if self._unpushed(view, view.tip(), state, feature, text) is None:
                    return replace(source, layout=theirs, branch=state.branch)
            except (SettingsError, GitUnavailableError, OSError, UnicodeError) as exc:
                source.failed.append(exc)
        return None

    def _published(
        self, source: TicketSource, state: RunState, ticket: Ticket | None, result: dict[str, Any]
    ) -> dict[str, Any]:
        """A published source holds only what was published: what remains is that the cursor
        names the feature's branch, the product branch is on the origin, and an issued
        ticket's product head is in it."""
        root, product = source.root, source.head
        result = {**result, "placement_commit": source.published}
        try:
            layout = self.layout
            claimed = layout.archives or layout.feature_of_branch(state.branch) == layout.own
            if not claimed or state.branch != source.branch:
                return {**result, "publication": "cursor branch is not the feature's"}
            ref = f"refs/remotes/origin/{source.branch}^{{commit}}"
            if git_answer(root, "rev-parse", "--verify", "--quiet", ref).returncode:
                return {**result, "publication": "product branch not on the origin"}
            head = ticket.product_head if ticket else product
            if (
                head != product
                and git_answer(root, "merge-base", "--is-ancestor", head, product).returncode
            ):
                return {**result, "publication": "issued product head not in the product branch"}
            result["product_reachable"] = True
            if not self.problems:
                result.update(remote_ready=True, publication="published")
        except (SettingsError, GitUnavailableError, OSError, UnicodeError) as exc:
            source.failed.append(exc)
            why = cause(exc, root, self.layout.root)
            result["publication"] = f"unreadable placement or product ref: {why}"
        return result


def collect(
    source: TicketSource, state: RunState, needs: tuple[str, ...], *, delivered: bool = False
) -> Inputs:
    """What the unit takes, read from *source*. *delivered*: *source* is what `Inputs.delivered`
    gave, whose product code is another checkout's and says nothing of the run's review."""
    root, layout, head = source.root, source.layout, source.head
    problems: list[str] = []
    if not layout.archives:
        home = layout.home_of(layout.path("run", state.run))
        if not home or home.after_merge or home.feature != layout.own:
            problems.append("unowned feature or cursor")
    if source.branch != state.branch:
        problems.append("wrong product branch")
    misplaced = tuple(problems)
    if not head:
        raise RunStateError("unreadable product HEAD")
    origin = git_answer(root, "remote", "get-url", "origin")
    # The origin may include a password or itself be a local path. Export neither.
    url = origin.stdout.strip()
    if origin.returncode or ":" not in url or url.startswith("file:"):
        # A local repository may move while the ticket is open. A host path is
        # neither its identity nor an input. Use the root of its product history.
        first = git_answer(root, "rev-list", "--max-parents=0", "--first-parent", head)
        if first.returncode or not first.stdout.strip():
            raise RunStateError("unreadable local product history")
        repo = digest(first.stdout.strip())
    else:
        repo = digest(redact_url(url))
    revisions = {}
    files = {}
    tree = code_tree(root, head)
    for name in needs:
        if name == "followup":
            from fr.run.followup import obligations

            # The declaration is reviewed once its review step is done: what a later step
            # takes is the reviewed pin, what review itself takes is the recorded one.
            review = state.steps.get("review")
            try:
                owed = obligations(
                    source.config_root,
                    state,
                    layout=layout,
                    reviewed=review is not None and review.state == "done",
                    tree=None if delivered else tree,
                )
                if owed.source is None or owed.digest is None:
                    raise ValueError(f"{state.run}: no recorded followup declaration")
                files[name] = Input(name, state.run, owed.source, owed.digest)
                revisions[name] = owed.digest
            except (ValueError, SettingsError, OSError) as exc:  # the text names its remedy
                problems.append(
                    f"unreadable followup or stale review: {cause(exc, root, layout.root)}"
                )
            continue
        scope = name.removeprefix("journal:")
        refs = {
            step.emitted[scope]
            for step in state.steps.values()
            if step.emitted and scope in step.emitted
        }
        if scope not in REPO_TRACKED_ARTIFACTS:
            # Non-file tokens (reports, journal output, etc.) may be witnessed only by
            # their producer's record. Do not treat their value as a path or print it.
            if refs:
                revisions[name] = digest(sorted(refs))
            continue
        try:
            if len(refs) != 1:
                raise RunStateError(f"no unique {name}")
            value = next(iter(refs))
            entry = (
                _journal(layout, scope, value)
                if scope != name
                else artifact(layout, name, value, legacy=workflow_schema(state) == 1)
            )
            files[name] = entry
            revisions[name] = entry.revision
        except (OSError, ValueError, SettingsError, RunStateError) as exc:
            problems.append(f"unreadable or unowned {name}: {cause(exc, root, layout.root)}")
    return Inputs(
        layout,
        repo,
        layout.own or digest((repo, state.branch)),
        head,
        tree,
        revisions,
        files,
        tuple(problems),
        misplaced,
    )
