"""Open ends an archive leaves behind — listing and selecting them (spec
2026-10-06-archive-followups-design §C, R8–R9).

An *open end* is a finding whose folded state is `open` or `out-of-scope` in a
journal an archive moved. Its qualified id, `<scope>/<slug>/<id>`, is the one
token the issue marker, the closeout brief and `fr archive --issues` share:
finding ids are unique only within one journal, and one `--branch` archive
moves a spec journal and a plan journal.

Listing and selection are pure reads. `file_open_ends` is the one place that
talks to the forge (through the `GhClient` it is handed), and `write_back` the
one that appends to a journal."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Never

from fr.artifacts.layout import layout_for, layout_over, repo_rel
from fr.journal.model import (
    SCOPE_DIRS,
    TRACKED_BY_RE,
    JournalEntry,
    append_journal_entry,
    effective_finding_states,
    journal_entries,
    journal_now,
    leftover_ids,
    parse_journal,
    resolution_entry,
    resolve_journal_read_path,
    superseded,
)

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout
    from fr.ghclient import GhClient

__all__ = [
    "FOLLOW_UP_LABEL",
    "Filed",
    "OpenEnd",
    "context_for",
    "ends_of",
    "file_open_ends",
    "journals_from_log",
    "marker",
    "marker_for",
    "existing_markers",
    "inert_comments",
    "open_ends",
    "select",
    "write_back",
    "FiledOwed",
    "OwedEnd",
    "file_owed_ends",
    "OWED_LIST_LIMIT",
    "UNSUPPORTED_LISTING",
    "owed_ends",
    "configured_origin",
    "owed_identity",
    "owed_marker",
    "authored_by",
    "is_owned_issue",
    "owned_owed_key",
    "owners",
    "manual_owed_preview",
    "write_manual_owed",
    "write_owed_back",
]

FOLLOW_UP_LABEL = "follow-up"

_OPEN_STATES = ("open", "out-of-scope")
_DIR_TO_SCOPE = {d: s for s, d in SCOPE_DIRS.items()}


@dataclass(frozen=True)
class OpenEnd:
    scope: str
    slug: str
    id: str
    title: str
    body: str
    state: str
    path: Path
    """The journal that holds the finding."""
    leftover: bool = False
    """A leftover of the run (spec 2026-12-01-run-leftovers-phase R5): filed at archive,
    when nothing can be fixed any more, and its issue says so."""
    after: Path | None = None
    """Where its write-back goes when not in `path`: the part of the journal that is recorded
    after the feature merged (spec 2026-12-12-fr-branch-layout R5)."""

    @property
    def qid(self) -> str:
        return f"{self.scope}/{self.slug}/{self.id}"


def journals_from_log(moves: list[tuple[Path, Path]]) -> list[tuple[str, str]]:
    """The `(scope, slug)` of every journal an archive moved, in move order —
    read off destinations under `implemented/journals/<scope-dir>/`."""
    found: list[tuple[str, str]] = []
    for _src, dst in moves:
        kind, slug = layout_over(Path("."), "repo").id_of(dst.as_posix()) or ("", "")
        head, _, sub = kind.rpartition("-")
        scope = _DIR_TO_SCOPE.get(sub) if head == "journal-archived" else None
        if scope is not None and (scope, slug) not in found:
            found.append((scope, slug))
    return found


def _ends_in(repo_root: Path, scope: str, slug: str) -> list[OpenEnd]:
    path = resolve_journal_read_path(repo_root, scope, slug)  # type: ignore[arg-type]
    entries = journal_entries(repo_root, scope, slug)  # type: ignore[arg-type]
    return ends_of(scope, slug, entries, path)


def ends_of(
    scope: str, slug: str, entries: list[JournalEntry], path: Path, after: Path | None = None
) -> list[OpenEnd]:
    """The open and out-of-scope findings of one journal's *entries*, each naming *path*
    and *after* (`OpenEnd`): the reader `fr archive` and the quiet close-out share,
    the one reading a checkout's file, the other a journal read through the view."""
    states = effective_finding_states(entries)
    leftovers = set(leftover_ids(entries))
    gone = superseded(entries)  # a finding that came back is filed once, as its newest
    ends: list[OpenEnd] = []
    for e in entries:
        if e.kind != "finding" or e.resolves is not None or e.id in gone:
            continue
        if states.get(e.id) in _OPEN_STATES and not any(x.id == e.id for x in ends):
            ends.append(
                OpenEnd(
                    scope, slug, e.id, e.title, e.body, str(states[e.id]), path,
                    leftover=e.id in leftovers, after=after,
                )
            )  # fmt: skip
    return ends


def open_ends(repo_root: Path, journals: list[tuple[str, str]]) -> list[OpenEnd]:
    """Every open or out-of-scope finding of the named journals (R8)."""
    return [end for scope, slug in journals for end in _ends_in(repo_root, scope, slug)]


def select(listed: list[OpenEnd], spec: str, repo_root: Path) -> tuple[list[OpenEnd], list[str]]:
    """Resolve an `--issues` value to open ends (R9): `all`, or a comma list of
    qualified ids (read from their journal, live or archived) and bare ids
    (accepted only when exactly one LISTED end carries it).

    Returns `(chosen, refusals)`. Any refusal means the caller files nothing."""
    if spec.strip() == "all":
        return list(listed), []
    chosen: list[OpenEnd] = []
    refused: list[str] = []
    for token in (t.strip() for t in spec.split(",")):
        if not token:
            continue
        end, why = _resolve_token(token, listed, repo_root)
        if end is None:
            refused.append(f"{token}: {why}")
        elif end not in chosen:
            chosen.append(end)
    return chosen, refused


def _resolve_token(
    token: str, listed: list[OpenEnd], repo_root: Path
) -> tuple[OpenEnd | None, str]:
    parts = token.split("/")
    if len(parts) == 1:
        hits = [e for e in listed if e.id == token]
        if len(hits) == 1:
            return hits[0], ""
        if not hits:
            return None, "no open or out-of-scope finding with that id among those listed"
        return None, "ambiguous — name one of " + ", ".join(e.qid for e in hits)
    if len(parts) != 3 or parts[0] not in SCOPE_DIRS or not all(parts):
        return None, "not a qualified id (expected <scope>/<slug>/<id>)"
    scope, slug, fid = parts
    hit = next((e for e in _ends_in(repo_root, scope, slug) if e.id == fid), None)
    if hit is None:
        return None, "no open or out-of-scope finding with that id in that journal"
    return hit, ""


def marker(end: OpenEnd) -> str:
    """The body marker that identifies an end's issue (R11)."""
    return marker_for(end.qid)


def marker_for(qid: str) -> str:
    """The body marker of the issue filed for the qualified id *qid*."""
    return f"<!-- fr:journal {qid} -->"


def inert_comments(text: str) -> str:
    """*text* with every HTML comment opener and closer escaped (`&lt;!--`, `--&gt;`):
    text quoted into an issue body cannot plant an `fr:journal` marker that a later
    lookup reads back as fr's own (review l-security-r3). It still reads the same."""
    return text.replace("<!--", "&lt;!--").replace("-->", "--&gt;")


def existing_markers(gh: GhClient, repo: str) -> MarkerLookup:
    """The open issues this account filed, by the marker their body ends in."""
    return _existing_markers(gh, repo)


@dataclass(frozen=True)
class Filed:
    end: OpenEnd
    url: str | None = None
    reused: bool = False
    error: str | None = None


def _shown(repo_root: Path, path: Path) -> str:
    """*path* below the checkout, or below the placement branch that keeps it: an issue names
    no directory of this host."""
    from fr.artifacts.layout import layout_for

    if path.is_relative_to(repo_root):
        return path.relative_to(repo_root).as_posix()
    return layout_for(repo_root, read_only=True).name_of(path)


def _issue_body(end: OpenEnd, repo_root: Path, context: list[str]) -> str:
    journal = _shown(repo_root, end.path)
    lines = [inert_comments(end.body.strip() or end.title), "", f"Journal: `{journal}`"]
    if end.leftover:
        lines[:0] = [
            "**An unauthorized leftover of the run:** this change's own work (a reviewer's "
            "in-scope finding, or the run's own note) was moved out of scope without the "
            "operator and the run delivered without fixing it.",
            "",
        ]
    lines.extend(f"Context: `{c}`" for c in context)
    lines += ["", marker(end)]
    return "\n".join(lines)


_MARKER_LINE = re.compile(r"^<!-- fr:journal (\S+) -->$")


OPEN_ENDS_LIST_LIMIT = 1000
"""The cap on the open-issue listing `_existing_markers` reads; reaching it fails closed."""


@dataclass(frozen=True)
class MarkerLookup:
    """What `_existing_markers` learned: the found markers, or why it cannot be trusted."""

    found: dict[str, str]
    reason: str | None = None


def _existing_markers(gh: GhClient, repo: str) -> MarkerLookup:
    """`marker -> url` of the open issues THIS account filed that end in a
    marker line, exactly as `_issue_body` writes it. An issue anyone else wrote,
    or one that merely quotes a marker mid-body, is never reused — reuse hands
    its URL to `tracked_by`, so a third party could otherwise redirect it.

    Fails closed (super-fr#1485, as `_existing_owed` does): a listing that failed,
    one that reached `OPEN_ENDS_LIST_LIMIT`, or no viewer to match authors against
    cannot say "no issue carries this marker", so the caller files nothing. A forge
    that cannot list issues at all (`UnsupportedForgeOperation`: glab, tea) keeps
    R11's fallback, no dedup: there the answer is a known gap, not an unknown one."""
    from fr.ghclient import UnsupportedForgeOperation

    try:
        issues = gh.list_issues(repo, "open", OPEN_ENDS_LIST_LIMIT, fields="number,url,body,author")
    except UnsupportedForgeOperation:
        return MarkerLookup({})
    except Exception as e:  # noqa: BLE001 — unknown state is not "no duplicate"
        return MarkerLookup({}, f"could not list the open issues ({type(e).__name__}: {e})")
    if len(issues) >= OPEN_ENDS_LIST_LIMIT:
        return MarkerLookup(
            {},
            f"the open-issue listing reached its limit of {OPEN_ENDS_LIST_LIMIT}, "
            "so an existing issue could be missed",
        )
    try:
        me = gh.viewer_login()
    except Exception as e:  # noqa: BLE001
        me, why = "", f"{type(e).__name__}: {e}"
    else:
        why = "the forge named no login"
    if not me:
        return MarkerLookup({}, f"could not tell which account files the issues ({why})")
    found: dict[str, str] = {}
    for issue in issues:
        author = issue.get("author")
        login = author.get("login") if isinstance(author, dict) else author
        url, body = issue.get("url"), str(issue.get("body") or "").rstrip()
        if not url or login != me or not body:
            continue
        m = _MARKER_LINE.match(body.splitlines()[-1].strip())
        if m:
            found.setdefault(m.group(1), str(url))
    return MarkerLookup(found)


def context_for(repo_root: Path, end: OpenEnd) -> list[str]:
    """The spec/plan the end belongs to, repo-relative, whichever location it
    is at now (archived or live) — independent of what this run moved. Outside `repo`, as
    the placement branch names it."""
    from fr.artifacts.layout import layout_for

    layout = layout_for(repo_root, read_only=True)
    if not layout.archives:
        found = layout.find(end.scope, end.slug) if end.scope in ("plan", "spec") else None
        return [layout.name_of(found[1])] if found is not None else []
    if end.scope == "plan":
        cands = [repo_rel(kind, end.slug) for kind in ("plan-archived", "plan")]
        return [c for c in cands if (repo_root / c).is_dir()][:1]
    if end.scope == "spec":
        cands = [
            repo_rel(kind, name)
            for kind in ("spec-archived", "spec")
            for name in (f"{end.slug}-design", end.slug)
        ]
        return [c for c in cands if (repo_root / c).is_file()][:1]
    return []


def file_open_ends(
    repo_root: Path,
    ends: list[OpenEnd],
    gh: GhClient,
    repo: str,
) -> list[Filed]:
    """One issue per end (R11): an open issue already carrying the end's
    marker is reused; a label that cannot be ensured is dropped; an error on
    one end is recorded on it and the rest proceed."""
    if not ends:
        return []
    lookup = _existing_markers(gh, repo)
    if lookup.reason is not None:
        return [Filed(e, error=lookup.reason) for e in ends]
    known = lookup.found
    labels = frozenset({FOLLOW_UP_LABEL})
    try:
        gh.ensure_labels(repo, [FOLLOW_UP_LABEL])
    except Exception:  # noqa: BLE001 — file without the label rather than not at all
        labels = frozenset()
    out: list[Filed] = []
    for end in ends:
        hit = known.get(end.qid)
        if hit is not None:
            out.append(Filed(end, url=hit, reused=True))
            continue
        try:
            url = gh.create_issue(
                repo,
                title=end.title,
                body=_issue_body(end, repo_root, context_for(repo_root, end)),
                labels=labels,
            )
        except Exception as e:  # noqa: BLE001 — a forge error is per finding (R10)
            out.append(Filed(end, error=str(e)))
            continue
        known[end.qid] = url
        out.append(Filed(end, url=url))
    return out


def write_back(filed: Filed) -> Path:
    """Append the `deferred` record for a filed (or reused) end to its journal
    at its current location (R12), or to the part of it that is recorded after the merge
    (`OpenEnd.after`), through the builder `fr journal resolve`
    uses. Returns the file it wrote; the caller stages it."""
    assert filed.url is not None
    entries = parse_journal(filed.end.path.read_text())
    path = filed.end.after or filed.end.path
    if path != filed.end.path and path.is_file():
        entries += parse_journal(path.read_text())
    target = next(e for e in entries if e.id == filed.end.id and e.resolves is None)
    entry = resolution_entry(
        target=target,
        scope=filed.end.scope,  # type: ignore[arg-type]
        taken={e.id for e in entries},
        created=journal_now(),
        state="deferred",
        body=f"Filed at archive as {filed.url}.",
        tracked_by=filed.url,
    )
    append_journal_entry(path, filed.end.slug, entry)
    return path


# --- owed actions (spec 2026-10-11-debt-engine §E, R21, R22) -----------------
#
# Filed OUTSIDE the `--issues`/`--no-issues` selection: an owed action is the
# operator's, never this change's to drop, so archive always files it — unless
# the repo declares `tracking: none`, when the journal holds it.

_SAFE_REPO = re.compile(r"^[\w.][\w.-]*(/[\w.-]+)+$")
_TRAILING_NUMBER = re.compile(r"/(\d+)/?$")


@dataclass(frozen=True)
class OwedEnd:
    scope: str
    slug: str
    id: str
    title: str
    key: str
    what: str
    how: str
    path: Path


def owed_marker(key: str) -> str:
    """The body marker that identifies an owed action's issue (R21)."""
    return f"<!-- fr-owed:{key} -->"


def owed_ends(repo_root: Path, journals: list[tuple[str, str]]) -> list[OwedEnd]:
    """Every open `owed` entry of the named journals not yet filed, each once."""
    from fr.journal.model import open_owed_ids, owed_fields, owed_filed_as, owed_key

    out: list[OwedEnd] = []
    for scope, slug in journals:
        path = resolve_journal_read_path(repo_root, scope, slug)  # type: ignore[arg-type]
        entries = journal_entries(repo_root, scope, slug)  # type: ignore[arg-type]
        filed = owed_filed_as(entries)
        still = set(open_owed_ids(entries))
        for e in entries:
            key = owed_key(e) if e.kind == "owed" else None
            if key is None or e.id not in still or e.id in filed:
                continue
            if any(o.key == key for o in out):
                continue
            fields = owed_fields(e)
            out.append(
                OwedEnd(
                    scope,
                    slug,
                    e.id,
                    e.title,
                    key,
                    fields.get("what", ""),
                    fields.get("how", ""),
                    path,
                )
            )
    return out


@dataclass(frozen=True)
class FiledOwed:
    end: OwedEnd
    ref: str | None = None
    reused: bool = False
    error: str | None = None
    unsupported: bool = False  # the forge cannot list issues: the entry stays in the journal


def _issue_ref(repo: str, number: object, url: object) -> str | None:
    """`owner/repo#n` when that is a valid reference, else the URL; `None`
    when neither is."""
    if not isinstance(number, int) and isinstance(url, str):
        m = _TRAILING_NUMBER.search(url)
        number = int(m.group(1)) if m else None
    if isinstance(number, int):
        ref = f"{repo}#{number}"
        if TRACKED_BY_RE.match(ref):
            return ref
    return url if isinstance(url, str) and TRACKED_BY_RE.match(url) else None


_OWED_MARKER_LINE = re.compile(r"^<!-- fr-owed:(\S+) -->$")


def owed_identity(repo_root: Path, *, allow_nested: bool = False) -> tuple[str | None, str]:
    """`(owner/repo, "")` — the repo every owed forge write acts on — or
    `(None, why)` when it cannot be trusted (review p3-r1).

    Taken from the origin remote's CONFIGURED url only (`git config
    remote.origin.url`, never the matrix): a committed `org:`/`repo:` must not
    be able to redirect owed filing, reuse or closing to another repo. When the
    matrix names a different repo than the remote, that disagreement is itself
    a refusal. The configured url, not `git remote get-url`, so a local
    `insteadOf` mirror never changes whose tracker this is. *allow_nested*
    accepts a GitLab `group/sub/project` path (the weekly debt commands)."""
    from fr.acceptance.model import AcceptanceError

    slug, why = configured_origin(repo_root, allow_nested=allow_nested)
    if slug is None:
        return None, why
    try:
        matrix = _matrix_identity(repo_root)
    except (AcceptanceError, OSError) as e:
        return None, f"cannot verify the acceptance fragments' repo: {e}"
    if matrix is not None and matrix.lower() != slug.lower():
        return None, f"the acceptance fragments name {matrix} but the origin remote is {slug}"
    return slug, ""


def configured_origin(repo_root: Path, *, allow_nested: bool) -> tuple[str | None, str]:
    """Validate the configured URL before a fetch. Only `owed_identity` authorizes filing."""
    import subprocess

    from fr import _hosts

    try:
        done = subprocess.run(
            ["git", "-C", str(repo_root), "config", "--get", "remote.origin.url"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as e:
        return None, f"cannot read the origin remote ({e})"
    url = done.stdout.strip() if done.returncode == 0 else ""
    slug = _hosts.slug_from_url(url) if url else None
    if not slug or not _SAFE_REPO.match(slug) or (slug.count("/") != 1 and not allow_nested):
        return None, f"the origin remote {_hosts.redact_url(url)!r} does not name an owner/repo"
    return slug, ""


def _matrix_identity(repo_root: Path) -> str | None:
    """The `repo:` the acceptance fragments carry (spec 2026-11-04, decision
    `fragment-repo-identity`), or None when there is none to read."""
    import yaml

    from fr.artifacts.paths import QUIET

    layout = layout_for(repo_root, read_only=True)
    if layout.placement == QUIET and layout.own is None:
        return _quiet_identity(repo_root, layout)

    for path in layout.held("acceptance-fragment").values():
        try:
            data = yaml.safe_load(path.read_text())
        except OSError, yaml.YAMLError:
            continue
        if isinstance(data, dict) and isinstance(data.get("repo"), str) and data["repo"]:
            return str(data["repo"])
    return None


class _IdentityOnly:
    """The fold may need PR labels to settle a row, never to read its repo."""

    def merged_prs(self, branch: str) -> Never:
        raise RuntimeError("no forge reads before the repository identity is verified")


def _quiet_identity(root: Path, layout: Layout) -> str | None:
    """A snapshot has no writer. Check its merged rows and any existing branch fragment."""
    from fr.acceptance.fold import effective
    from fr.acceptance.fragment import parse_fragment
    from fr.acceptance.model import AcceptanceError
    from fr.placement.merged import merged_features
    from fr.placement.quiet import branch_of

    view = merged_features(layout, root)
    if not view.ref or not view.index:
        raise AcceptanceError("cannot read the default ref; fetch the default branch")
    folded = effective(root, layout=layout, forge=_IdentityOnly())
    if folded.dropped:
        raise AcceptanceError(f"unreadable features: {', '.join(folded.dropped)}")
    matrix = folded.matrix
    identity = f"{matrix.org}/{matrix.repo}" if matrix.org and matrix.repo else None

    # A disputed merge contributes every readable version to the debt report.
    # An unreadable one cannot be ignored when authorizing a forge write.
    kind = "acceptance-fragment"
    disputed = [f.feature for f in layout.rows_merged(view).features if f.rows_untold]
    if disputed:
        for files in layout.versions(disputed, kind).values():
            for key, texts in files.items():
                for text in texts:
                    repo = parse_fragment(text, source=key).repo
                    if identity and identity.lower() != repo.lower():
                        raise AcceptanceError(f"{key} names {repo}, not {identity}")
                    identity = repo

    # A named checkout without a local fr worktree can still have a pushed
    # feature. Look it up, never mint one for a CI checkout.
    branch = branch_of(root)
    fid = layout.feature_of_branch(branch) if branch else None
    if fid is not None:
        for path in layout.held(kind, feature=fid).values():
            key = layout.name_of(path)
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError as e:
                raise AcceptanceError(f"{key}: not valid UTF-8") from e
            repo = parse_fragment(text, source=key).repo
            if identity and identity.lower() != repo.lower():
                raise AcceptanceError(f"acceptance fragments name {repo} and {identity}")
            identity = repo
    return identity


def owners(viewer: str | None, authors: Iterable[str] = ()) -> frozenset[str]:
    """The logins whose `fr:owed` issues and gate comments are fr's own: *viewer*, the account
    fr runs as (an empty one adds nothing), and *authors*, the repo's `pr_authors` where the
    caller trusts them (the gate backfill and its tracker closes, 2026-12-batch-forge-writes
    R7). `fr archive` and `fr journal resolve` pass the viewer alone."""
    # one spelling per account: two of a login would count as two accounts (p1-r17)
    return frozenset(login.lower() for login in (*authors, viewer) if login)


def authored_by(record: Mapping[str, object], trusted: Collection[str]) -> bool:
    """Whether *record*, an issue (`author: {login, is_bot}` or a login) or a comment
    (`author`, `is_bot`), was written by one of *trusted*: compared by
    `fr.triage.logins.matches`, case-insensitively and by account type. An empty login, or
    an empty *trusted*, matches nothing."""
    from fr.triage.logins import matches, record_is_bot

    author = record.get("author")
    if isinstance(author, Mapping):
        login, is_bot = author.get("login"), record_is_bot(author)
    else:
        login, is_bot = author, record_is_bot(record)
    return isinstance(login, str) and matches(login, is_bot, trusted)


def is_owned_issue(issue: dict[str, object], trusted: Collection[str]) -> bool:
    """Whether fr wrote this issue: authored by one of *trusted* (`authored_by`) and labelled
    `fr:owed`. The author/label half of `owned_owed_key`, shared with `fr gate backfill`."""
    from fr.labels import FR_OWED

    raw_labels = issue.get("labels")
    labels = {
        str(lab.get("name", "")) if isinstance(lab, dict) else str(lab)
        for lab in (raw_labels if isinstance(raw_labels, list) else [])
    }
    return FR_OWED.name in labels and authored_by(issue, trusted)


def owned_owed_key(issue: dict[str, object], trusted: Collection[str]) -> str | None:
    """The owed key an open issue stands for, when it is one fr may act on —
    THE predicate reuse (`fr archive`) and closing (`fr journal resolve`) share
    (review p3-r4): written by one of *trusted* (`owners`), labelled `fr:owed`, a
    numeric `number`, and its LAST line exactly an owed marker. `None` otherwise."""
    number = issue.get("number")
    body = str(issue.get("body") or "").rstrip()
    if not body or not is_owned_issue(issue, trusted):
        return None
    if not isinstance(number, int) or isinstance(number, bool):
        return None
    m = _OWED_MARKER_LINE.match(body.splitlines()[-1].strip())
    return m.group(1) if m else None


OWED_ISSUE_FIELDS = "number,url,body,author,labels"


OWED_LIST_LIMIT = 200  # the one cap on the `fr:owed` listing; reaching it fails closed
UNSUPPORTED_LISTING = "this forge cannot list issues by label: owed actions stay in the journal"


@dataclass(frozen=True)
class OwedLookup:
    """What `_existing_owed` learned: the found keys, or why it cannot be trusted."""

    found: dict[str, str]
    reason: str | None = None
    unsupported: bool = False


def _existing_owed(gh: GhClient, repo: str) -> OwedLookup:
    """`owed key -> owner/repo#n` of the open `fr:owed` issues in THIS repo (`repo`,
    from `owed_identity`) that `owned_owed_key` accepts. A reused ref is later
    CLOSED by `fr journal resolve`, so nothing anyone else wrote is reused.

    Fails closed (R12): a listing that reached `OWED_LIST_LIMIT` may have missed
    the marker, and one that failed knows nothing; either way the caller files
    nothing, because a guess is how a duplicate gets filed."""
    from fr.ghclient import UnsupportedForgeOperation
    from fr.labels import FR_OWED

    try:
        me = gh.viewer_login()
        issues = gh.list_issues(
            repo, "open", OWED_LIST_LIMIT, fields=OWED_ISSUE_FIELDS, labels=[FR_OWED.name]
        )
    except UnsupportedForgeOperation:
        return OwedLookup({}, UNSUPPORTED_LISTING, unsupported=True)
    except Exception as e:  # noqa: BLE001 — unknown state is not "no duplicate"
        return OwedLookup({}, f"could not list the open fr:owed issues ({type(e).__name__}: {e})")
    if len(issues) >= OWED_LIST_LIMIT:
        return OwedLookup(
            {},
            f"the open fr:owed listing reached its limit of {OWED_LIST_LIMIT}, "
            "so an existing issue could be missed",
        )
    found: dict[str, str] = {}
    for issue in issues:
        key = owned_owed_key(issue, owners(me))
        ref = f"{repo}#{issue.get('number')}"
        if key and TRACKED_BY_RE.match(ref):
            found.setdefault(key, ref)
    return OwedLookup(found)


def _owed_body(end: OwedEnd, repo_root: Path) -> str:
    journal = _shown(repo_root, end.path)
    lines = [
        f"Owed: {end.what or end.title}",
        "",
        f"Complete it, then discharge it: `{end.how}`" if end.how else "Complete it.",
        "",
        f"Journal: `{journal}` (entry `{end.id}`)",
        "",
        owed_marker(end.key),
    ]
    return "\n".join(lines)


def file_owed_ends(
    repo_root: Path, ends: list[OwedEnd], gh: GhClient, repo: str
) -> list[FiledOwed]:
    """One `fr:owed` issue per owed action (R21), idempotent by its owed key:
    an open issue already carrying the key's marker is reused. `repo` must be
    an `owner/repo` path — it reaches the forge CLI's argv."""
    from fr.labels import FR_OWED

    if not ends:
        return []
    if not _SAFE_REPO.match(repo):
        return [FiledOwed(e, error=f"repo {repo!r} is not owner/repo") for e in ends]
    lookup = _existing_owed(gh, repo)
    if lookup.reason is not None:
        return [FiledOwed(e, error=lookup.reason, unsupported=lookup.unsupported) for e in ends]
    known = lookup.found
    labels = frozenset({FR_OWED.name})
    try:
        gh.ensure_labels(repo, [FR_OWED])
    except Exception:  # noqa: BLE001 — file without the label rather than not at all
        labels = frozenset()
    out: list[FiledOwed] = []
    for end in ends:
        hit = known.get(end.key)
        if hit is not None:
            out.append(FiledOwed(end, ref=hit, reused=True))
            continue
        try:
            url = gh.create_issue(
                repo,
                title=f"Owed: {end.title}",
                body=_owed_body(end, repo_root),
                labels=labels,
            )
        except Exception as e:  # noqa: BLE001 — a forge error is per action
            out.append(FiledOwed(end, error=str(e)))
            continue
        ref = _issue_ref(repo, None, url)
        if ref is None:
            out.append(FiledOwed(end, error=f"the forge returned no issue reference ({url!r})"))
            continue
        known[end.key] = ref
        out.append(FiledOwed(end, ref=ref))
    return out


def write_owed_back(filed: FiledOwed) -> Path:
    """Append the `open` record carrying `filed_as=<ref>` (still owed) to the
    owed entry's journal. Returns the journal path; the caller stages it."""
    assert filed.ref is not None
    path = filed.end.path
    entries = parse_journal(path.read_text())
    target = next(e for e in entries if e.id == filed.end.id and e.resolves is None)
    entry = resolution_entry(
        target=target,
        scope=filed.end.scope,  # type: ignore[arg-type]
        taken={e.id for e in entries},
        created=journal_now(),
        state="open",
        body=f"Filed at archive as {filed.ref}; still owed until discharged.",
        phase=target.phase,
        filed_as=filed.ref,
    )
    append_journal_entry(path, filed.end.slug, entry)
    return path


def _manual_title(plan_name: str, n: int) -> str:
    return f"{plan_name}: manual phase {n} is not ticked"


def manual_owed_preview(repo_root: Path, plan_name: str, phases: list[int]) -> list[str]:
    """`<key> — <title>` for each manual phase `write_manual_owed` would record,
    writing nothing (R8: a hold on the default branch only says what it would)."""
    from fr.journal.model import OWED_KEY_RE, journal_path

    path = journal_path(repo_root, "plan", plan_name)
    taken = {e.id for e in parse_journal(path.read_text())} if path.exists() else set()
    return [
        f"{key} — {_manual_title(plan_name, n)}"
        for n in phases
        if f"manual-phase-{n}" not in taken and OWED_KEY_RE.match(key := f"plan:{plan_name}#p{n}")
    ]


def write_manual_owed(repo_root: Path, plan_name: str, phases: list[int]) -> Path | None:
    """One `owed` entry `manual-phase-<n>` (key `plan:<name>#p<n>`) per unticked
    manual phase holding the plan, into its plan journal (R22). Idempotent: a
    phase that already has its entry is skipped. Returns the journal path when
    anything was written; the caller stages it."""
    from fr.journal.model import OWED_KEY_RE, journal_path, owed_body

    path = journal_path(repo_root, "plan", plan_name)
    if path.exists():
        entries = parse_journal(path.read_text())
    else:
        entries = []
    taken = {e.id for e in entries}
    wrote = False
    for n in phases:
        eid = f"manual-phase-{n}"
        key = f"plan:{plan_name}#p{n}"
        if eid in taken or not OWED_KEY_RE.match(key):
            continue
        entry = JournalEntry(
            kind="owed",
            scope="plan",
            id=eid,
            created=journal_now(),
            phase=n,
            title=_manual_title(plan_name, n),
            body=owed_body(
                what=f"do manual phase {n} of {plan_name} and tick its steps",
                why="fr archive holds the plan until its manual phases are ticked",
                how=f"tick phase {n} (fr plan edit --tick), then fr archive "
                f"{repo_rel('plan', plan_name)}",
                key=key,
            ),
        )
        append_journal_entry(path, plan_name, entry)
        taken.add(eid)
        wrote = True
    return path if wrote else None
