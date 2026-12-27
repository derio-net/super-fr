#!/usr/bin/env python3
"""Change fragments: the one schema (spec 2026-09-26-version-bump-churn §3.A).

A PR that needs a release adds `.changes/<branch-slug>.yaml`:

    bump: minor            # patch | minor | major
    summary: one line, non-empty

`bump` and `summary` are required and no other key is accepted. The CI gate
(`check-change-fragment.py`), the release script and the unit tests all import
this module, so there is exactly one definition of a valid fragment.

Under the `repo` placement `.changes/` is super-fr's own release plumbing; under quiet the
fragment is the `change-fragment` artifact on the `fr` branch, in the feature's root
(`fr_fragment_path`), stored as the same two keys plus `schema_version: 1` (`parse_fr_text`).
The format is a deliberately tiny subset of YAML — flat `key: scalar` lines, plain
or quoted — parsed here with the stdlib so it runs under `uv run --no-project`.
Anything richer (a block scalar, a continuation line, a nested value) is
refused rather than guessed at.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from forge_env import credential_free_env  # noqa: E402
from versions import BUMPS, Version  # noqa: E402

KEYS = ("bump", "summary")
CHANGES_DIR = ".changes"
README = "README.md"

ARTIFACT_ROOT = "docs/fr"
"""A copy of `fr.artifacts.paths.ARTIFACT_ROOT`: the scripts run with no project installed.
tests/unit/test_tripwire_artifact_root.py pins it equal."""
FEATURES_DIR = "features"
FR_CHANGES_DIR = f"{ARTIFACT_ROOT}/changes"
FEATURE_FILE = "feature.yaml"
CHANGE_FILE = "change.yaml"
"""The clean layout's names (spec 2026-12-12-fr-branch-layout R4): a feature is the directory
`features/<YYYY-MM>/<name>/` holding `feature.yaml` (its `branch` and `fork`) and `change.yaml`.
tests/unit/test_changes_clean_layout.py pins the copies against `fr.artifacts.layout`."""
"""Below a quiet or stealth feature root, `KIND_DIRS["change"]` (spec
2026-12-09-quiet-cutover R54): `tests/unit/test_change_model.py` pins the copies."""

_LINE_RE = re.compile(r"^([A-Za-z_][\w-]*)\s*:(.*)$")


class FragmentError(ValueError):
    """An invalid fragment; the message names the file and the field."""


class GitReadError(RuntimeError):
    """git could not list or read the `fr` branch: no answer, never "no fragment"."""


@dataclass(frozen=True)
class Fragment:
    path: Path
    bump: str
    summary: str
    literal: bool = False
    """Read from `fr` (quiet): rendered by `inert_summary`, never as Markdown."""


def _quoted(raw: str) -> str:
    """A quoted scalar, then optionally a ` #` comment; any other trailing text is refused."""
    quote, i = raw[0], 1
    while i < len(raw):
        if quote == "'" and raw.startswith("''", i):
            i += 2
            continue
        if quote == '"' and raw[i] == "\\":
            i += 2
            continue
        if raw[i] == quote:
            break
        i += 1
    else:
        raise ValueError("unterminated quoted value")
    body, rest = raw[1:i], raw[i + 1 :]
    if rest.strip() and not re.match(r"\s+#", rest):
        raise ValueError(f"unexpected text after the closing quote: {rest.strip()!r}")
    return body.replace("''", "'") if quote == "'" else body.replace('\\"', '"')


def _scalar(raw: str) -> str:
    """A plain or quoted YAML scalar on one line; either may carry a ` #` comment."""
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        return _quoted(raw)
    if raw.startswith("#"):
        return ""
    return re.split(r"\s+#", raw, maxsplit=1)[0].strip()


def parse_text(text: str, name: str) -> tuple[str, str]:
    """Validate fragment text; return `(bump, summary)` or raise naming `name`."""

    def fail(field: str, why: str) -> FragmentError:
        return FragmentError(f"{name}: {field}: {why}")

    values: dict[str, str] = {}
    last: str | None = None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0].isspace():
            raise fail(last or "fragment", "must be a single line (continuation line found)")
        match = _LINE_RE.match(line)
        if not match:
            raise fail("fragment", f"not a `key: value` line: {line!r}")
        key, raw = match.group(1), match.group(2)
        if key not in KEYS:
            raise fail(key, f"unknown key (allowed: {', '.join(KEYS)})")
        if key in values:
            raise fail(key, "duplicate key")
        if raw.strip()[:1] in ("|", ">"):
            raise fail(key, "must be a single line (block scalar found)")
        try:
            values[key] = _scalar(raw)
        except ValueError as exc:
            raise fail(key, str(exc)) from None
        last = key

    bump = values.get("bump")
    if bump is None:
        raise fail("bump", "missing")
    if bump not in BUMPS:
        raise fail("bump", f"{bump!r} is not one of {', '.join(BUMPS)}")
    summary = values.get("summary")
    if summary is None:
        raise fail("summary", "missing")
    if not summary.strip():
        raise fail("summary", "must not be empty")
    if "\n" in summary:
        raise fail("summary", "must be a single line")
    return bump, summary.strip()


def parse_fragment(path: Path) -> Fragment:
    path = Path(path)
    bump, summary = parse_text(path.read_text(), str(path))
    return Fragment(path, bump, summary)


def is_fragment_path(rel: str) -> bool:
    """A repo-relative path that is a fragment: `.changes/<name>.yaml`, top level."""
    parts = rel.split("/")
    return len(parts) == 2 and parts[0] == CHANGES_DIR and parts[1].endswith(".yaml")


def aggregate(fragments: list[Fragment]) -> str | None:
    """The highest bump among `fragments`, or None when there are none."""
    if not fragments:
        return None
    return max((f.bump for f in fragments), key=BUMPS.index)


def bumped(version: str, bump: str | None) -> str:
    """`version` moved by `bump` (None leaves a final as is), in semver spelling.

    An RC (`X.Y.Z-rc.N` or `X.Y.ZrcN`) is based on the last final it implies, never
    int-split: a bump it already carries lands on its final X.Y.Z (`versions.Version`).
    """
    return Version.parse(version).bumped(bump).semver


def load_pending(repo: Path) -> list[Fragment]:
    """Every fragment under `<repo>/.changes/`, sorted by name; invalid ones raise."""
    directory = Path(repo) / CHANGES_DIR
    if not directory.is_dir():
        return []
    return [parse_fragment(p) for p in sorted(directory.glob("*.yaml")) if p.name != README]


def feature_id(branch: str) -> str:
    """A copy of `fr.artifacts.paths.feature_id`: `feat/a-b` -> `feat__a-b`."""
    return branch.replace("/", "__")


_SAFE_ID = re.compile(r"[A-Za-z0-9._-]+")


_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
FORK_SEPARATOR = ".."
"""Between a fork's owner and its branch's id in a fork fragment's id (p5-r1): no branch can
hold `..` (`git check-ref-format`), so no branch of this repository has an id with it, and a
fork's fragment can never be another branch's. A copy of `fr.change.write.FORK_SEPARATOR`."""


def fragment_id(key: str) -> str:
    """The feature id a fragment of *key* is filed under: a head branch of this repository
    (`feat/a` -> `feat__a`), or a fork's head `<owner>:<branch>` (`alice:feat/a` ->
    `alice..feat__a`, p5-r1). A key that is not one safe path segment raises `FragmentError`:
    a head branch is repo content, never trusted."""
    owner, sep, branch = key.rpartition(":")
    if sep and not _OWNER.fullmatch(owner):
        raise FragmentError(f"head {key!r}: {owner!r} is not a forge account name")
    fid = feature_id(branch)
    if not _SAFE_ID.fullmatch(fid) or not fid.strip(".") or ".." in branch or ":" in branch:
        raise FragmentError(f"branch {branch!r} cannot name a feature root")
    return f"{owner}{FORK_SEPARATOR}{fid}" if sep else fid


def fr_fragment_path(key: str) -> str:
    """The path of the fragment of *key* (`fragment_id`) on the `fr` branch."""
    fid = fragment_id(key)
    return f"{FEATURES_DIR}/{fid}/{FR_CHANGES_DIR}/{fid}.yaml"


def feature_claim(text: str) -> tuple[str | None, str | None]:
    """`(branch, fork)` that a `feature.yaml` names: its own small reader (these scripts import
    nothing of fr), for the flat top-level `branch:` and `fork:` lines `fr` writes. Anything it
    cannot read as a plain or quoted scalar is None, and a top-level key written twice makes the
    file no claim at all (`(None, None)`), as fr's strict loader refuses such a file: the
    feature is nobody's. `fr.placement.release_reader` holds a copy of this rule and of
    `clean_fragment_path`'s, for an approval's digest; a test pins both equal."""
    found: dict[str, str | None] = {}
    seen: set[str] = set()
    for line in text.splitlines():
        match = _LINE_RE.match(line)
        if not match:
            continue
        key = match.group(1)
        if key in seen:
            return None, None
        seen.add(key)
        if key in ("branch", "fork"):
            try:
                found[key] = _scalar(match.group(2)) or None
            except ValueError:
                found[key] = None
    return found.get("branch"), found.get("fork")


def _git_out(repo: Path, *args: str, stdin: str | None = None) -> str:
    """git's output; a failure raises `GitReadError`, naming the command and what git said."""
    import subprocess

    done = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=False, input=stdin,
        env=credential_free_env(),
    )  # fmt: skip
    if done.returncode != 0:
        raise GitReadError(f"`git {' '.join(args[:2])}` failed: {done.stderr.strip()}")
    return done.stdout


_CLAIMS: dict[tuple[str, str], tuple[str | None, str | None]] = {}
"""`(repo, blob id)` -> what that `feature.yaml` claims: a blob never changes, so the many
commits of a release's PRs read each feature file once."""
_MAX_FEATURE_FILE = 256 * 1024


def _claims_of(repo: Path, blobs: set[str]) -> dict[str, tuple[str | None, str | None]]:
    """The claim of each blob, one `git cat-file --batch` for those not read before."""
    import subprocess

    key = str(repo)
    todo = sorted(b for b in blobs if (key, b) not in _CLAIMS)
    if todo:
        done = subprocess.run(
            ["git", "cat-file", "--batch"],
            cwd=repo,
            input="".join(f"{b}\n" for b in todo).encode(),
            capture_output=True,
            check=False,
            env=credential_free_env(),
        )
        if done.returncode != 0:
            said = done.stderr.decode("utf-8", "replace").strip()
            raise GitReadError(f"`git cat-file --batch` failed: {said}")
        data, pos = done.stdout, 0
        for blob in todo:
            end = data.find(b"\n", pos)
            if end < 0:
                raise GitReadError(f"`git cat-file --batch` gave no answer for {blob}")
            head = data[pos:end].split()
            pos = end + 1
            claim: tuple[str | None, str | None] = (None, None)
            if len(head) == 3 and head[1] == b"blob":
                size = int(head[2])
                if size <= _MAX_FEATURE_FILE:
                    claim = feature_claim(data[pos : pos + size].decode("utf-8", "replace"))
                pos += size + 1
            _CLAIMS[(key, blob)] = claim
    return {b: _CLAIMS.get((key, b), (None, None)) for b in blobs}


def clean_fragment_path(repo: Path, sha: str, key: str) -> str | None:
    """The `change.yaml` of the feature that *key* (a head branch, or `<owner>:<branch>` of a
    fork) names at *sha*, in the clean layout; None when no feature does. A branch name used
    again makes several features: the `change.yaml` a commit changed last, in the order of the
    history and whatever the dates, is taken (`newest_of`), and `load_released` then tells
    whether that change is this PR's. A fork's fragment is never the branch of this
    repository (and the reverse): `fork` must equal the owner.

    One `git ls-tree` of `features/` and, for the `feature.yaml` blobs not read before by an
    earlier call, one `git cat-file --batch`: the work does not grow with the features once
    they are read, and a release asks for every one of its PRs. A git failure raises
    `GitReadError`."""
    fork, sep, branch = key.rpartition(":")
    if not sep:
        fork = ""
    listing = _git_out(repo, "ls-tree", "-r", "-z", sha, "--", f"{FEATURES_DIR}/")
    files: dict[str, str] = {}
    for entry in listing.split("\0"):
        meta, _, path = entry.partition("\t")
        parts = meta.split()
        if len(parts) == 3 and path.count("/") == 3 and path.startswith(f"{FEATURES_DIR}/"):  # noqa: PLR2004
            files[path] = parts[2]
    feature_files = {p: o for p, o in files.items() if p.endswith(f"/{FEATURE_FILE}")}
    claims = _claims_of(repo, set(feature_files.values()))
    found = [
        p.removesuffix(FEATURE_FILE) + CHANGE_FILE
        for p, blob in feature_files.items()
        if claims[blob] == (branch, fork or None)
        and p.removesuffix(FEATURE_FILE) + CHANGE_FILE in files
    ]
    if len(found) <= 1:
        return found[0] if found else None
    return newest_of(repo, sha, found)


def newest_of(repo: Path, sha: str, paths: list[str]) -> str:
    """The one of *paths* a commit changed last on *sha*'s first-parent line: its order, never
    a date written in a commit (spec 2026-12-batch-release-fragment-pin R4). The greatest
    name when that commit changed several, or none of them ever changed."""
    out = _git_out(repo, "log", "-1", "-z", "--first-parent", "--format=", "--name-only", sha,
                   "--", *paths)  # fmt: skip
    touched = {name.strip() for name in out.split("\0")} & set(paths)
    return max(touched or paths)


def changed_since(repo: Path, previous: str | None, commit: str, rel: str) -> bool:
    """Whether a commit of `fr` after *previous* (None: from the start) and up to *commit*,
    on its first-parent line, changed *rel*. A git failure raises `GitReadError`."""
    span = commit if previous is None else f"{previous}..{commit}"
    return bool(_git_out(repo, "log", "-1", "--first-parent", "--format=%H", span, "--", rel)
                .strip())  # fmt: skip


def fragment_path_at(repo: Path, sha: str, key: str) -> str | None:
    """Where *key*'s fragment is on `fr` at *sha*: the old layout's path when the file is
    there (a PR merged before the conversion), else the clean layout's by `branch` and `fork`."""
    old = fr_fragment_path(key)
    if _fr_show(repo, sha, old) is not None:
        return old
    return clean_fragment_path(repo, sha, key)


def head_key(pr: dict[str, object]) -> str | None:
    """The key a merged PR's fragment is filed under (p5-r1): its head branch when it was
    merged from this repository, `<owner>:<branch>` (the forge's `headRepositoryOwner`) from a
    fork, None when the facts cannot tell which."""
    head = pr.get("headRefName")
    if not isinstance(head, str) or not head:
        return None
    cross = pr.get("isCrossRepository")
    if cross is False:
        return head
    owner = pr.get("headRepositoryOwner")
    login = owner.get("login") if isinstance(owner, dict) else None
    if cross is True and isinstance(login, str) and _OWNER.fullmatch(login):
        return f"{login}:{head}"
    return None


def iso_time(stamp: object) -> datetime | None:
    """*stamp* as a time with its zone, None when it is no such ISO time."""
    if not isinstance(stamp, str) or not stamp:
        return None
    try:
        when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo is not None else None


def previous_merge(prs: list[dict[str, object]], key: str, before: object) -> datetime | None:
    """The newest merge among *prs* of a PR whose head is *key*, earlier than *before* (an ISO
    time; None: any): a fragment last changed at or before it belongs to that PR (p5-r2)."""
    limit = iso_time(before) if before is not None else None
    times = [
        when
        for pr in prs
        if head_key(pr) == key
        and (when := iso_time(pr.get("mergedAt"))) is not None
        and (limit is None or when < limit)
    ]
    return max(times, default=None)


def last_change(repo: Path, ref: str, rel: str) -> datetime | None:
    """When *rel* last changed on *ref* (its newest commit's committer date), None if never.
    For `check-change-fragment.py`'s hint to an author alone: a committer date decides nothing
    in a release (spec 2026-12-batch-release-fragment-pin R1)."""
    import subprocess

    done = subprocess.run(
        ["git", "log", "-1", "--format=%cI", ref, "--", rel],
        cwd=repo, capture_output=True, text=True, check=False, env=credential_free_env(),
    )  # fmt: skip
    return iso_time(done.stdout.strip()) if done.returncode == 0 else None


def is_fresh(changed: datetime | None, previous: datetime | None) -> bool:
    """Whether a fragment changed after the previous merge from the same head (p5-r2), by
    dates: `check-change-fragment.py`'s hint to an author alone. A release asks
    `changed_since`, by the push log's commits."""
    return changed is not None and (previous is None or changed > previous)


def parse_fr_text(text: str, name: str) -> tuple[str, str]:
    """A fragment as stored on the `fr` branch: `parse_text`'s two keys plus a leading
    `schema_version: 1` line (the only other key accepted)."""
    kept: list[str] = []
    stamp: str | None = None
    for line in text.splitlines():
        match = _LINE_RE.match(line)
        if match and match.group(1) == "schema_version":
            if stamp is not None:
                raise FragmentError(f"{name}: schema_version: duplicate key")
            stamp = match.group(2).strip()
            continue
        kept.append(line)
    if stamp is not None and stamp != "1":
        raise FragmentError(f"{name}: schema_version: {stamp!r} is not 1")
    return parse_text("\n".join(kept), name)


def _fr_show(repo: Path, sha: str, rel: str) -> str | None:
    import subprocess

    done = subprocess.run(
        ["git", "show", f"{sha}:{rel}"], cwd=repo, capture_output=True, text=True, check=False,
        env=credential_free_env(),
    )  # fmt: skip
    return done.stdout if done.returncode == 0 else None


def inert_summary(summary: str) -> str:
    """A quiet fragment's *summary* as ONE Markdown code span (p5-r3..r5): the fragment is not
    reviewed in a pull request, so no link, autolink (a bare URL, `www.`), mention, reference,
    math, list or HTML in it may render as markup. Control characters and line breaks become
    spaces; the fence is one backtick longer than any run inside, padded by a space."""
    text = " ".join(re.sub(r"[\x00-\x1f\x7f\x85\u2028\u2029]", " ", summary).split())
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    return f"{fence} {text or '(no summary)'} {fence}"


def rendered(fragment: Fragment) -> str:
    """*fragment*'s summary as the release notes show it: as written under `repo` (it was
    reviewed in the diff, R54), `inert_summary` for a fragment read from `fr`."""
    return inert_summary(fragment.summary) if fragment.literal else fragment.summary


STALE = "whose fragment is the earlier PR's from that head"
_SHA = re.compile(r"[0-9a-f]{40}")


class Released(NamedTuple):
    """What `load_released` read: the *fragments*, the PRs with none (*missing*), and the PRs
    left out because their fragment did not change since the previous merge from their head
    (*stale*), which a release names."""

    fragments: list[Fragment]
    missing: list[str]
    stale: list[str]


def load_released(repo: Path, merged_prs: list[dict[str, object]], fr_sha: str) -> Released:
    """The fragments of *merged_prs* (each a forge fact), each read on `fr` where the push log
    says `fr` stood just before the PR's merge (spec 2026-12-batch-release-fragment-pin R1 to
    R4): its `frCommit` (`fr.release_fragments.place`; None when `fr` did not exist, so it has
    none). A record with no `frCommit` (a driver one release behind) is read at *fr_sha*, with
    no freshness test.

    A PR's fragment is filed under its `head_key`: its branch when merged from this
    repository, `<owner>:<branch>` from a fork (p5-r1), which a maintainer writes with `fr
    change add --branch <owner>:<branch>` (a fork contributor cannot write `fr`). When an
    earlier PR merged from the same head, the record says where `fr` stood then
    (`frPrevious`), and the fragment counts only when a commit after that one changed it
    (p5-r2, R3): a reused branch name does not inherit the last PR's fragment. No date
    written in a commit decides anything. An invalid fragment raises `FragmentError`, and a
    listing git cannot give `GitReadError`."""
    found: list[Fragment] = []
    missing: list[str] = []
    stale: list[str] = []
    for pr in merged_prs:
        head = pr.get("headRefName")
        key = head_key(pr)
        label = f"#{pr.get('number')} ({key or head})"
        if key is None:
            missing.append(label)
            continue
        try:
            fr_fragment_path(key)
        except FragmentError:
            missing.append(label)
            continue
        at = pr.get("frCommit", fr_sha)
        if at is None:  # merged before fr existed
            missing.append(label)
            continue
        if not isinstance(at, str) or not _SHA.fullmatch(at):
            raise FragmentError(f"{label}: frCommit {at!r} is no commit")
        rel = fragment_path_at(repo, at, key)
        text = None if rel is None else _fr_show(repo, at, rel)
        if text is None or rel is None:
            missing.append(label)
            continue
        if "frPrevious" in pr:
            previous = pr["frPrevious"]
            if previous is not None and (not isinstance(previous, str)
                                         or not _SHA.fullmatch(previous)):  # fmt: skip
                raise FragmentError(f"{label}: frPrevious {previous!r} is no commit")
            if not changed_since(repo, previous, at, rel):
                stale.append(f"{label}, {STALE}")
                continue
        bump, summary = parse_fr_text(text, f"{at[:12]}:{rel}")
        found.append(Fragment(Path(rel), bump, summary, literal=True))
    return Released(found, missing, stale)


def names_quiet(text: str) -> bool:
    """Whether a switch file (`.fr/settings.yaml`) names `placement: quiet` on a live line,
    as `fr.placement.quiet.parse_switch_text` reads it (pinned by a shared table test)."""
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = re.match(r"^placement:\s*([A-Za-z]+)\s*(#.*)?$", line)
        if match:
            return match.group(1) == "quiet"
    return False


def is_quiet(repo: Path) -> bool:
    """The repo is quiet: `origin/fr-config:.fr/settings.yaml` (as last fetched) says so."""
    text = _fr_show(repo, "refs/remotes/origin/fr-config", ".fr/settings.yaml")
    return text is not None and names_quiet(text)
