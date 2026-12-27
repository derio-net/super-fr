"""The files a release could take as a PR's change fragment, by the release's own rule (spec
2026-12-batch-release-fragment-pin R7, R11).

The release reads `fr` with a small reader of its own, `scripts/changes.py`, for the scripts
import nothing of fr. It takes any `features/<x>/<y>/feature.yaml` with a flat `branch:` line,
so also a file fr's index refuses: a directory name that is no feature's, or text that is no
valid `feature.yaml`. An approval's digest must cover every file that reader could take, and
which of several it takes, so both rules are copied here (`candidates`, `pick_order`), and
`tests/unit/test_triage_approved_fragment.py` holds each equal. A change of either is a change
of both.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from pathlib import Path
from typing import Final

from fr.artifacts import paths
from fr.artifacts.layout import FEATURE_FILE, repo_rel
from fr.artifacts.view import _git, _objects, _sizes
from fr.placement.forms import plain_path
from fr.settings import SettingsError

CHANGE_FILE: Final = "change.yaml"
MAX_FEATURE_FILE: Final = 256 * 1024
"""A longer `feature.yaml` names no branch, and is not loaded."""
_LINE: Final = re.compile(r"^([A-Za-z_][\w-]*)\s*:(.*)$")
_SAFE_ID: Final = re.compile(r"[A-Za-z0-9._-]+")
_OWNER: Final = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
_FORK_SEPARATOR: Final = ".."

Claim = tuple[str | None, str | None]
"""The (branch, fork owner) a `feature.yaml` names."""


def _quoted(raw: str) -> str | None:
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
        return None
    body, rest = raw[1:i], raw[i + 1 :]
    if rest.strip() and not re.match(r"\s+#", rest):
        return None
    return body.replace("''", "'") if quote == "'" else body.replace('\\"', '"')


def _scalar(raw: str) -> str | None:
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        return _quoted(raw)
    if raw.startswith("#"):
        return ""
    comment = re.search(r"\s#", raw)  # never `\s+#`: a long run of spaces takes that minutes
    return (raw[: comment.start()] if comment else raw).strip()


def feature_claim(text: str) -> Claim:
    """What a `feature.yaml` with *text* names, as the script's `feature_claim` reads it."""
    found: dict[str, str | None] = {}
    seen: set[str] = set()
    for line in text.splitlines():
        match = _LINE.match(line)
        if not match:
            continue
        key = match.group(1)
        if key in seen:
            return None, None
        seen.add(key)
        if key in ("branch", "fork"):
            found[key] = _scalar(match.group(2)) or None
    return found.get("branch"), found.get("fork")


def old_path(branch: str, fork: str | None) -> str | None:
    """Where the old layout kept the fragment of *branch* (the script's `fr_fragment_path`);
    None for a head it refuses to name a path by, whose PR has no fragment in a release."""
    fid = branch.replace("/", "__")
    if fork is not None and not _OWNER.fullmatch(fork):
        return None
    if not _SAFE_ID.fullmatch(fid) or not fid.strip(".") or ".." in branch or ":" in branch:
        return None
    fid = f"{fork}{_FORK_SEPARATOR}{fid}" if fork is not None else fid
    return f"{paths.FEATURES_DIR}/{fid}/{repo_rel('change', fid)}"


class ReleaseReader:
    """The release's candidates in the repository at *repo*: one listing and one batch read for
    each commit, whatever the number of heads asked about."""

    def __init__(self, repo: Path) -> None:
        self._repo = repo
        self._trees: dict[str, tuple[dict[str, str], dict[str, Claim]]] = {}
        self._claims: dict[str, Claim] = {}  # blob id -> its claim: a blob never changes

    def candidates(self, commit: str, branch: str, fork: str | None) -> dict[str, str]:
        """Path -> blob id of every file the release could read as the fragment of *branch* (of
        the fork owner *fork*) at *commit*."""
        old = old_path(branch, fork)
        if old is None:
            return {}
        files, claims = self._tree(commit)
        found = [
            f"{directory}/{CHANGE_FILE}"
            for directory, claim in claims.items()
            if claim == (branch, fork)
        ]
        return {path: files[path] for path in (old, *found) if path in files}

    def pick_order(self, commit: str, paths: Collection[str]) -> list[str]:
        """*paths* in the order the release would take them at *commit*: the one its history
        changed last first, by the script's `pick_order`."""
        if len(paths) <= 1:
            return list(paths)
        argv = ["log", "-z", "--first-parent", "--format=%x01", "--name-only", commit, "--",
                *sorted(paths)]  # fmt: skip
        out = _git(self._repo, argv).decode("utf-8", "surrogateescape")
        left, order = set(paths), []
        for one in out.split("\x01"):
            touched = {name.strip("\n") for name in one.split("\0")} & left
            order += sorted(touched, reverse=True)
            left -= touched
        return order + sorted(left, reverse=True)

    def _tree(self, commit: str) -> tuple[dict[str, str], dict[str, Claim]]:
        """(path -> blob id of the files below the features directory, a feature's directory ->
        what its `feature.yaml` names) at *commit*."""
        if commit not in self._trees:
            top = f"{paths.FEATURES_DIR}/"
            listing = _git(self._repo, ["ls-tree", "-r", "-z", commit, "--", top])
            files: dict[str, str] = {}
            for entry in listing.decode("utf-8", "surrogateescape").split("\0"):
                meta, _, path = entry.partition("\t")
                if path and meta.split()[1] == "blob":  # a submodule's entry is no file
                    files[path] = meta.split()[2]
            named = {
                path.removesuffix(f"/{FEATURE_FILE}"): blob
                for path, blob in files.items()
                if path.count("/") == 3 and path.endswith(f"/{FEATURE_FILE}")  # noqa: PLR2004
            }
            self._read(commit, {f"{d}/{FEATURE_FILE}": blob for d, blob in named.items()})
            self._trees[commit] = (files, {d: self._claims[blob] for d, blob in named.items()})
        return self._trees[commit]

    def _read(self, commit: str, files: dict[str, str]) -> None:
        """Take what each of *files* (path -> blob id, as *commit* lists them) names. One git
        does not hold raises `SettingsError`: whose fragment is there cannot be told."""
        paths_of = {blob: path for path, blob in files.items() if blob not in self._claims}
        todo = sorted(paths_of)
        sizes = _sizes(self._repo, todo) if todo else {}
        read: dict[str, Claim] = dict.fromkeys(todo, (None, None))
        if missing := [paths_of[blob] for blob in todo if blob not in sizes]:
            raise SettingsError(
                f"git lists {commit[:12]}:{plain_path(missing[0])} and cannot read it"
            )
        small = [blob for blob in todo if sizes[blob] <= MAX_FEATURE_FILE]
        for blob, got in zip(small, _objects(self._repo, small), strict=True):
            if got is not None:
                read[blob] = feature_claim(got[2].decode("utf-8", "replace"))
        self._claims.update(read)  # only once every one was read: a failed read is no claim
