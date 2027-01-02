"""The privacy guard: a private repo's issue never reaches a public state repo (spec
2026-10-07-cloud-triage R8, §C).

One predicate, `leak_risk`: a key whose repo is not public (private or internal) bound
for a state repo that is public. Two guards call it:

- `guard_write` — every engine write of `judgements.yaml` that adds a key to a judged set,
  a batch or a wave (`fr.commands.triage_batch_cmd._save`, which `batch create`, `batch
  edit --add-issue` and the wave setters all go through). The scope's repos' visibility
  is read from facts, refreshed by every collect; a repo facts do not name is read live.
- `guard_state` — every push of the state ref (`state_ref.push_state`, the lease push
  included) and every `state export`. The state repo's own visibility is ALWAYS read live
  (`GET repos/{state_repo}`) immediately before writing, whether or not it is in the scope
  and whether or not `facts.json` exists, and an unreadable answer refuses: a repo whose
  visibility changed, or a hand-edited file, is caught before it leaves the workspace.

Both guards also scan every file the write carries (R8, R9): with a public state repo and
some look-for repo not public, a carried file (the `state_ref.REF_FILES` walk for a push, the
`state_sync` durable set for an export) that names such a repo, as `owner/name` or as
`name#<digits>` (the latter unless a public look-for repo shares the name), refuses, naming
the file and the repo and never the matched text. An unreadable carried file refuses. The
look-for set is the facts' repos (else the scope's), plus the keys' and debt repos'; an org
scope with no usable facts cannot be listed and raises `VisibilityUnreadable`.

A looping drive skips the pass on an unreadable answer and retries, nothing written.

A key's repo whose visibility cannot be read never reaches a public state repo either:
it refuses as unreadable (retried by a looping drive, gh#1144), and a key whose repo
cannot even be named counts as private. A scope with no state repo is never checked: its
state stays in the workspace.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from fr.triage.errors import TriageError
from fr.triage.model import Facts, Scope, load_judgements, load_scope_facts, normalize_key
from fr.triage.snapshot import strict_snapshots

ClientFor = Callable[[str], Any]
"""OWNER/REPO -> the forge client that reads its visibility (`GhClient.repo_visibility`)."""


class PrivacyError(TriageError):
    """A write would put a private repo's issue into a public state repo, or the state
    repo's visibility could not be read."""


class VisibilityUnreadable(PrivacyError):  # noqa: N818 - named by the spec
    """The state repo's visibility, or with a public state repo a key's repo's, could not
    be read (rate limit, timeout, 5xx, an unsupported backend). Nothing is known to leak,
    so a looping drive skips the pass and retries (gh#1134, gh#1144); every other caller
    still refuses."""


DEBT_KEY_SUFFIX = "#debt"
"""The suffix of the key a snapshot's debt repo enters the guard under (triage-hardening R12):
`<owner/repo>#debt`, which can never be an issue key, so `refusal` words it as debt."""


STATE_REPO = "state repo"
EXPORT_DESTINATION = "export destination"
"""What a guarded write goes to: the scope's state repo (the default) or the repo an export
copies into (spec 2026-11-30-forge-text-redaction R6). It only words the refusal."""


def _this(state_repo: str, target_kind: str) -> str:
    """`this scope's state repo X`, or `this <target_kind> X`."""
    if target_kind == STATE_REPO:
        return f"this scope's state repo {state_repo}"
    return f"this {target_kind} {state_repo}"


def refusal(issue: str, repo: str, state_repo: str, target_kind: str = STATE_REPO) -> str:
    """THE refusal line, shared by every call site (P3.T4.S4)."""
    where = _this(state_repo, target_kind)
    fix = (
        "move the scope's state to a private repo"
        if target_kind == STATE_REPO
        else f"export to a private {target_kind}"
    )
    if issue.endswith(DEBT_KEY_SUFFIX):
        return (
            f"a carried snapshot holds debt figures of {repo}, which is not public, and "
            f"{where} is public: its state ref and exports would leak "
            f"them. Drop those snapshots, or {fix} (cloud-triage R8)"
        )
    if "#" not in issue:
        return (
            f"the ranking names chart {issue} of {repo}, which is not public, and {where} is "
            f"public: its state ref and exports would leak it. Drop that entry's chart, "
            f"or {fix} (cloud-triage R8)"
        )
    return (
        f"{issue} is an issue of {repo}, which is not public, and {where} is public: "
        f"its state ref and exports would leak it. Keep {issue} out, "
        f"or {fix} (cloud-triage R8)"
    )


def refusal_file(file: str, repo: str, state_repo: str, target_kind: str = STATE_REPO) -> str:
    """THE refusal line for a carried file; it never quotes the matched text (R8)."""
    fix = (
        "the scope's state to a private repo"
        if target_kind == STATE_REPO
        else f"the export to a private {target_kind}"
    )
    return (
        f"{file} in the state directory names {repo}, which is not public, and "
        f"{_this(state_repo, target_kind)} is public: its state ref and exports would leak it. "
        f"Move {fix}, or remove that mention (cloud-triage R8)"
    )


def unreadable(state_repo: str, target_kind: str = STATE_REPO) -> str:
    return (
        f"cannot read the visibility of the {target_kind} {state_repo} from the forge; refusing "
        "to write state that may hold private issues to it (cloud-triage R8)"
    )


def unreadable_members(repos: list[str], state_repo: str, target_kind: str = STATE_REPO) -> str:
    return (
        f"cannot read the visibility of {', '.join(repos)} from the forge, and "
        f"{_this(state_repo, target_kind)} is public; refusing to write state that may hold "
        "private issues to it (cloud-triage R8)"
    )


def is_public(visibility: str | None) -> bool:
    return visibility == "public"


VISIBILITY_ORDER: dict[str, int] = {"private": 0, "internal": 1, "public": 2}
"""How far a repo is seen, least first. A visibility this list does not name must never
pass a guard: `more_visible` reads it as the most visible on the side being placed and as
the least visible on the side it is placed beside."""


def more_visible(a: str, b: str) -> bool:
    """Is a repo of visibility *a* seen more widely than one of visibility *b*? The
    stealth placement refuses a tracking repo more visible than its target (spec
    2026-11-04-repo-feature-settings R24 "privacy"), beside `leak_risk`'s issue rule.
    Fail closed both ways (review p4-r8): an unrecognised *a* counts as public, an
    unrecognised *b* as private."""
    top = max(VISIBILITY_ORDER.values())
    return VISIBILITY_ORDER.get(a, top) > VISIBILITY_ORDER.get(b, -1)


def leaks(
    keys: Mapping[str, str], state_repo: str, visibility: Mapping[str, str | None]
) -> list[tuple[str, str]]:
    """`(key, repo)` for each key in *keys* (key -> OWNER/REPO) whose repo is not public,
    when the state repo is public; `[]` otherwise. An unknown key repo is not public."""
    if not is_public(visibility.get(state_repo)):
        return []
    return [(k, r) for k, r in sorted(keys.items()) if not is_public(visibility.get(r))]


def leak_risk(
    keys: Mapping[str, str], state_repo: str, visibility: Mapping[str, str | None]
) -> bool:
    """True iff a key's repo is private and the state repo public (R8)."""
    return bool(leaks(keys, state_repo, visibility))


def check_or_refuse(
    keys: Mapping[str, str],
    state_repo: str,
    visibility: Mapping[str, str | None],
    target_kind: str = STATE_REPO,
) -> None:
    """Raise `PrivacyError` naming every leaking issue, its repo and the state repo; or
    `VisibilityUnreadable` when the state repo's visibility is unknown and some key is
    not public, or when it is public and some key's repo could not be read (gh#1144). A
    certain leak outranks an unreadable repo; a repo no scope member names is a leak, as
    it can never be read."""
    if visibility.get(state_repo) is None:
        if any(not is_public(visibility.get(r)) for r in keys.values()):
            raise VisibilityUnreadable(unreadable(state_repo, target_kind))
        return
    found = leaks(keys, state_repo, visibility)
    certain = [(k, r) for k, r in found if visibility.get(r) is not None or _unnamed(r)]
    if certain:
        raise PrivacyError("; ".join(refusal(k, r, state_repo, target_kind) for k, r in certain))
    if found:
        raise VisibilityUnreadable(
            unreadable_members(sorted({r for _, r in found}), state_repo, target_kind)
        )


def live_visibility(client: Any, repo: str) -> str | None:
    """*repo*'s visibility as the forge answers now, lowercased; None when it cannot be
    read (a failed call, an unsupported backend, an empty answer)."""
    try:
        value = client.repo_visibility(repo)
    except Exception:  # noqa: BLE001 - every failure is "unreadable", which refuses
        return None
    return value.lower() if isinstance(value, str) and value else None


def key_repos(keys: Iterable[str], scope: Scope, facts: Facts | None) -> dict[str, str]:
    """key -> OWNER/REPO: from the facts' issues when they hold it, else from the scope
    (an org's `owner/<name>`, a repo or group member named `<name>`). A ranked chart,
    `<name>:<slug>`, is named by its `<name>` as a key is. A key naming no
    repo of the scope is kept, under the scope's owner, or `UNKNOWN_OWNER` when the scope
    has several, so its visibility is read (or counts as private), never skipped (p3-r8)."""
    from_facts = {normalize_key(f"{i.repo.split('/', 1)[1]}#{i.number}"): i.repo
                  for i in (facts.issues if facts else [])}  # fmt: skip
    members = [scope.target] if scope.kind == "repo" else list(scope.repos)
    by_name: dict[str, set[str]] = {}
    for member in members:
        by_name.setdefault(member.split("/", 1)[1].lower(), set()).add(member)
    by_full = {r.lower(): r for r in members}
    owners = {r.split("/", 1)[0] for r in members} if scope.kind != "org" else {scope.owner}
    out: dict[str, str] = {}
    for key in keys:
        canon = normalize_key(key)
        name = re.split(r"[#:]", canon, maxsplit=1)[0]
        matching = by_name.get(name, set())
        if len(matching) > 1:
            # A basename key can refer to either repo. Neither may leak to public state.
            out.update({f"{repo.lower()}{canon[len(name) :]}": repo for repo in matching})
            continue
        repo = from_facts.get(canon) or next(iter(matching), None)
        if repo is None and "/" in name:
            # A snapshot's PR key is `OWNER/REPO#n`: the repo is named in full.
            repo = by_full.get(name, name)
        if repo is None:
            # A key naming no repo of the scope (hand-edited, or left from a repo removed
            # from it) is never skipped (p3-r8): its repo is the scope's one owner's, read
            # like any other; with several owners it cannot be named, so it is unreadable.
            owner = next(iter(owners)) if len(owners) == 1 else UNKNOWN_OWNER
            repo = f"{owner}/{name}"
        out[canon] = repo
    return out


UNKNOWN_OWNER = "<unknown owner>"
"""The owner of a key's repo that no scope member names, in a scope of several owners:
its visibility cannot be read, so it counts as private (p3-r8)."""


def _fill(
    vis: dict[str, str | None], repos: Iterable[str], client_for: ClientFor
) -> dict[str, str | None]:
    for repo in sorted(set(repos) - vis.keys()):
        vis[repo] = None if _unnamed(repo) else live_visibility(client_for(repo), repo)
    return vis


def _unnamed(repo: str) -> bool:
    return repo.startswith(f"{UNKNOWN_OWNER}/")


def guard_write(
    new_keys: Iterable[str],
    *,
    scope: Scope,
    facts: Facts,
    state_repo: str | None,
    client_for: ClientFor,
) -> None:
    """Refuse a judgements write that adds *new_keys* when one is private and the state
    repo public. Visibility comes from facts; the forge is asked only for a repo facts do
    not name, and the state repo only when some new key is not public."""
    keys = list(new_keys)
    if state_repo is None or not keys:
        return
    repos = key_repos(keys, scope, facts)
    vis: dict[str, str | None] = dict(facts.visibility)
    _fill(vis, repos.values(), client_for)
    if all(is_public(vis.get(r)) for r in repos.values()):
        return
    _fill(vis, [state_repo], client_for)
    check_or_refuse(repos, state_repo, vis)


def state_keys(state_dir: Path) -> list[str]:
    """Every issue key the state directory's ref files name: judged issues, batch and
    pattern members, ranked features' epic refs and charts (`<repo-name>:<slug>`), and
    classified origins. An unreadable file is a `TriageError`: what cannot be read cannot be
    shown safe."""
    from fr.triage.origins import load_origins

    keys: set[str] = set()
    path = state_dir / "judgements.yaml"
    if path.exists():
        judgements = load_judgements(path)
        keys |= set(judgements.issues)
        keys |= {k for b in judgements.batches for k in b.ids}
        keys |= {k for p in judgements.patterns for k in p.ids}
        keys |= {f.ref for f in judgements.features if f.ref is not None}
    keys |= set(load_origins(state_dir / "origins.yaml").issues)
    for snap in strict_snapshots(state_dir):
        keys |= {*snap.issues, *snap.prs}
    return sorted(normalize_key(k) for k in keys)


def state_repos(state_dir: Path) -> list[str]:
    """Every repo the carried snapshots' debt figures name (R12): their visibility is
    checked like a key's repo. An unreadable snapshot is a `TriageError`."""
    repos = {r for snap in strict_snapshots(state_dir) for r in (snap.debt or {})}
    return sorted(repos)


def guard_state(
    state_dir: Path,
    *,
    scope: Scope,
    state_repo: str,
    client_for: ClientFor,
    carried: Sequence[str] | None = None,
    read: Callable[[str], bytes] | None = None,
    target_kind: str = STATE_REPO,
) -> None:
    """Refuse to push or export *state_dir* to *state_repo* when that would leak (R8). The
    state repo's visibility is read live first, and unreadable refuses; only when it is
    public are the keys read, their repos' visibility taken from facts (when present and
    for this scope) or read live. Then every file the write *carries* (default: the
    `REF_FILES` walk; an export passes its durable set) is scanned for a mention of a repo
    that is not public (R8, R9); nothing is read when every look-for repo is public.
    *read* gives each carried file's bytes: a push passes the blobs of the commit it built,
    so the bytes scanned are the bytes pushed (no window for a write in between).
    *target_kind* names what *state_repo* is in the refusal text: `STATE_REPO` (default), or
    `EXPORT_DESTINATION` for the repo an export copies into (forge-text-redaction R6)."""
    now = live_visibility(client_for(state_repo), state_repo)
    if now is None:
        raise VisibilityUnreadable(unreadable(state_repo, target_kind))
    if not is_public(now):
        return
    facts_path = state_dir / "facts.json"
    facts = None
    if facts_path.exists():
        try:
            facts = load_scope_facts(facts_path, scope)
        except TriageError:
            facts = None  # unusable facts: every repo is read live instead
    repos = key_repos(state_keys(state_dir), scope, facts)
    # A debt repo is a repo, not a key: it enters as its own name (`owner/repo`).
    repos.update({f"{r.lower()}{DEBT_KEY_SUFFIX}": r for r in state_repos(state_dir)})
    vis: dict[str, str | None] = dict(facts.visibility) if facts else {}
    vis[state_repo] = now
    _fill(vis, repos.values(), client_for)
    check_or_refuse(repos, state_repo, vis, target_kind)
    look_for = _look_for(scope, facts, repos)
    _fill(vis, look_for, client_for)
    if all(is_public(vis.get(r)) for r in look_for):
        return
    files = carried_files(state_dir) if carried is None else list(carried)
    found = carried_text_leaks(files, look_for, vis, root=state_dir, read=read)
    certain = [(f, r) for f, r in found if vis.get(r) is not None or _unnamed(r)]
    if certain:
        raise PrivacyError(
            "; ".join(refusal_file(f, r, state_repo, target_kind) for f, r in certain)
        )
    if found:
        raise VisibilityUnreadable(
            unreadable_members(sorted({r for _, r in found}), state_repo, target_kind)
        )


_BEFORE = r"(?<![\w.-])"
_AFTER = r"(?![\w-])(?!\.\w)"
_CHART_GAP = r"(?:[\s:\"'`*\\]|</?(?:code|strong|b|em)>|&(?:quot|#x27|#39);)++"
"""What stands between `chart` and its value: the colon, quotes, spaces and marks, as written in
YAML, JSON, Markdown or HTML, at least one, so the word `charter:` names no repo `er`. Possessive,
and no two of its parts start alike, so a long run is read once."""


def repo_patterns(
    look_for: Iterable[str], visibility: Mapping[str, str | None]
) -> dict[str, re.Pattern[str]]:
    """repo -> the pattern that names it in text, for each look-for repo that is not public:
    `owner/name`, and `name#<digits>` and a chart reference (`chart` then `name:<slug>`, with a
    colon, quotes or marks between) unless a public look-for repo shares the name (an issue ref
    of that name is then the public one's); a `name:<word>` in prose is no chart reference.
    Case-insensitive, bounded so that `acme/secretive`, `xacme/secret` and `acme/secret-two` do
    not match."""
    repos = sorted(set(look_for))
    public_names = {
        r.split("/", 1)[1].lower() for r in repos if "/" in r and is_public(visibility.get(r))
    }
    out: dict[str, re.Pattern[str]] = {}
    for repo in repos:
        if is_public(visibility.get(repo)):
            continue
        owner, _, name = repo.partition("/")
        alts = [] if _unnamed(repo) else [re.escape(repo) + r"(?:\.wiki)?(?:\.git)?"]
        if name and name.lower() not in public_names:
            alts.append(rf"{re.escape(name)}#\d+")
            alts.append(rf"chart{_CHART_GAP}{re.escape(name)}:[a-z0-9][a-z0-9-]*")
        if alts:
            out[repo] = re.compile(f"{_BEFORE}(?:{'|'.join(alts)}){_AFTER}", re.IGNORECASE)
    return out


def carried_text_leaks(
    files: Iterable[str | Path],
    look_for: Iterable[str],
    visibility: Mapping[str, str | None],
    *,
    root: Path | None = None,
    read: Callable[[str], bytes] | None = None,
) -> list[tuple[str, str]]:
    """`(file, repo)` for each carried file whose path or text names a look-for repo that
    is not public (R8), files as given, repos as the look-for set spells them. The text is
    scanned as written and again with format characters removed and percent-escapes
    decoded, so `acme/se<ZWSP>cret` and `acme%2Fsecret` are found too. *read* gives a file's
    bytes (default: read from *root*); a file that cannot be read is a `PrivacyError`
    naming it: what cannot be read cannot be shown safe."""
    patterns = repo_patterns(look_for, visibility)
    found: list[tuple[str, str]] = []
    if not patterns:
        return found
    for file in files:
        try:
            if read is not None:
                raw = read(str(file))
            else:
                raw = (root / file if root is not None else Path(file)).read_bytes()
        except OSError as exc:
            raise PrivacyError(
                f"{file} in the state directory cannot be read ({exc.strerror or 'error'}); "
                "refusing to write state that may name a non-public repo (cloud-triage R8)"
            ) from exc
        text = raw.decode("utf-8", errors="replace")
        # The path rides the ref too; its suffix is dropped so `acme/secret.md` names it.
        where = str(PurePosixPath(str(file)).with_suffix(""))
        views = (where, _normalised(where), text, _normalised(text))
        found += [
            (str(file), repo) for repo, pat in patterns.items() if any(pat.search(v) for v in views)
        ]
    return found


def _normalised(text: str) -> str:
    """*text* as a reader or a browser would see it: percent-escapes decoded, NFKC applied
    and format characters (Unicode Cf: zero-width, bidi) removed, repeated until nothing
    changes, so `%E2%80%8B` and a double-encoded `%252F` cannot hide a name."""
    from urllib.parse import unquote

    for _ in range(8):  # each round only shortens or decodes; a bound for safety
        out = unquote(unicodedata.normalize("NFKC", text))
        out = "".join(c for c in out if unicodedata.category(c) != "Cf")
        if out == text:
            break
        text = out
    return text


def carried_files(state_dir: Path) -> list[str]:
    """What a state ref push carries: the `REF_FILES` walk (regular files, no symlinks)."""
    from fr.triage.state_ref import ref_entries

    return ref_entries(state_dir)


def durable_files(state_dir: Path) -> list[str]:
    """What a state export carries: the `state_sync` durable set, symlinks left out."""
    from fr.triage.state_sync import durable_entries

    return sorted(rel for rel, link in durable_entries(state_dir) if not link)


def _look_for(scope: Scope, facts: Facts | None, repos: Mapping[str, str]) -> set[str]:
    if facts is not None:
        base = list(facts.repos)
    elif scope.kind == "org":
        raise VisibilityUnreadable(
            f"cannot list the repos of the org scope {scope.name} without usable facts, and "
            "this scope's state repo is public; run `fr triage collect` for this scope and "
            "retry (cloud-triage R8)"
        )
    else:
        base = [scope.target] if scope.kind == "repo" else list(scope.repos)
    return {*base, *repos.values()}
