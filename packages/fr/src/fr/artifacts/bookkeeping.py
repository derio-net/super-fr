"""What fr keeps about a feature itself, beside the feature's artifacts: the branch that owns
it, the product commit it started on, the product heads it has had, and its merge records
(spec 2026-12-12-fr-branch-layout R4, R5).

A caller asks for a value or records one, and never opens the files that hold them
(`tests/unit/test_tripwire_artifact_paths.py`): `feature.yaml` and `after-merge/merged.yaml` in
the clean layout (`fr.artifacts.clean_layout.CleanBookkeeping`), and the four here in the old
one, which only a conversion reads.

`bookkeeping_in(directory)` is for a caller that holds a feature's directory, and
`Layout.bookkeeping(feature)` for one that holds its id. `is_bookkeeping`, `new_bookkeeping`
and `bookkeeping_problems` are for `fr placement move`, which builds and checks a feature's
files before they are on disk.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, Protocol

import yaml

from fr.artifacts import paths

Item = Literal["owner", "base", "heads", "merged"]

MERGE_RECORDS: Final = "merged.yaml"
_FILES: Final[Mapping[Item, str]] = {
    "owner": paths.FEATURE_OWNER,
    "base": paths.FEATURE_BASE,
    "heads": paths.FEATURE_HEADS,
    "merged": MERGE_RECORDS,
}
_SHA_LINE: Final = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


class Bookkeeping(Protocol):
    """What fr keeps about one feature."""

    @property
    def claimed(self) -> bool:
        """Whether a branch has recorded itself as the feature's owner."""

    @property
    def branch_text(self) -> str | None:
        """What is recorded as the owning branch, unjudged: it is input from whoever can push
        to the placement branch (`fr.placement.quiet.owner_of` judges it)."""

    @property
    def base(self) -> str | None:
        """The product commit the feature started on."""

    @property
    def heads(self) -> Sequence[str]:
        """The product heads `fr push` recorded, oldest first."""

    @property
    def merge_records(self) -> Path:
        """The file of the feature's merge records: a list of its own."""

    @property
    def stamp(self) -> object:
        """A value that moves when any of these do (`stat` only)."""

    def claim(self, branch: str, base: str | None, *, fork: str | None = None) -> tuple[Path, ...]:
        """Record *branch* (of the fork owner *fork*, when it is a fork's) as the owner and
        *base* as where it started; the files written."""

    def add_head(self, sha: str, *, merged: bool = False) -> Path | None:
        """Record the product head *sha* after the others; the file written, None when it
        was there. *merged*: the caller knows that the feature has merged, which nobody
        recorded yet."""

    def snapshot(self) -> Mapping[Path, bytes | None]:
        """The bytes of every file this writes, for `restore`."""

    def restore(self, before: Mapping[Path, bytes | None]) -> None:
        """Put back what `snapshot` gave."""

    def where(self, item: Item) -> Path:
        """The file a message names for *item*; never opened by a caller."""


@dataclass(frozen=True)
class FilesBookkeeping:
    """`OWNER`, `BASE`, `HEADS` and `merged.yaml` in the feature's *directory*."""

    directory: Path

    def where(self, item: Item) -> Path:
        return self.directory / _FILES[item]

    @property
    def claimed(self) -> bool:
        return self.where("owner").exists()

    @property
    def branch_text(self) -> str | None:
        try:
            return self.where("owner").read_text()
        except OSError, UnicodeDecodeError:
            return None

    @property
    def base(self) -> str | None:
        found = _sha_lines(self.where("base"))
        return found[0] if found else None

    @property
    def heads(self) -> list[str]:
        return list(dict.fromkeys(_sha_lines(self.where("heads"))))

    @property
    def merge_records(self) -> Path:
        return self.where("merged")

    @property
    def stamp(self) -> object:
        return tuple(_stat(self.where(item)) for item in _FILES)

    def claim(self, branch: str, base: str | None, *, fork: str | None = None) -> tuple[Path, ...]:
        self.directory.mkdir(parents=True, exist_ok=True)
        owner = self.where("owner")
        owner.write_text(f"{branch}\n")
        if base is None:
            return (owner,)
        self.where("base").write_text(f"{base}\n")
        return (owner, self.where("base"))

    def add_head(self, sha: str, *, merged: bool = False) -> Path | None:
        return None if sha in self.heads else append(self.where("heads"), f"{sha}\n")

    def snapshot(self) -> dict[Path, bytes | None]:
        files = [self.where(item) for item in _FILES]
        return {f: f.read_bytes() if f.is_file() else None for f in files}

    def restore(self, before: Mapping[Path, bytes | None]) -> None:
        for path, data in before.items():
            if data is None:
                path.unlink(missing_ok=True)
            elif not path.is_file() or path.read_bytes() != data:
                path.write_bytes(data)


def shown_item(item: Item) -> str:
    """How a message names the file of *item*, below the feature's directory."""
    return _FILES[item]


def bookkeeping_in(directory: Path) -> Bookkeeping:
    """What fr keeps about the feature whose directory is *directory*."""
    return FilesBookkeeping(Path(directory))


def is_full_sha(text: str) -> bool:
    """Whether *text* is a full SHA-1 or SHA-256 commit id: the only thing a base, a head and
    a stealth placement file's `product_head` may hold. They are input from whoever can push
    to the placement's repo and reach git argv, so anything else is dropped (lens
    l-security-r2)."""
    return bool(_SHA_LINE.fullmatch(text))


def append(path: Path, text: str) -> Path:
    """Add *text* at the end of *path*, after a newline when its last line has none."""
    before = path.read_text(encoding="utf-8") if path.is_file() else ""
    if before and not before.endswith("\n"):
        before += "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(before + text, encoding="utf-8")
    return path


def _sha_lines(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return []
    return [line.strip() for line in text.splitlines() if is_full_sha(line.strip())]


def _stat(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_size, st.st_mtime_ns)


# --- a feature's files before they are on disk (`fr placement move`) --------------------


def is_bookkeeping(rel: str) -> bool:
    """Whether the file *rel* of a feature, below its directory, is fr's own bookkeeping and
    no artifact."""
    return rel in _FILES.values()


def new_bookkeeping(
    branch: str, *, base: str | None = None, head: str | None = None, records: str | None = None
) -> dict[str, bytes]:
    """The files that say all of this about a feature, by their name below its directory."""
    held: dict[Item, str | None] = {
        "owner": f"{branch}\n",
        "heads": f"{head}\n" if head else None,
        "base": f"{base}\n" if base else None,
        "merged": records,
    }
    return {_FILES[item]: text.encode() for item, text in held.items() if text is not None}


def merge_records_of[T](files: Mapping[str, T]) -> T | None:
    """The merge records among a feature's *files*, by name below its directory."""
    return files.get(MERGE_RECORDS)


def bookkeeping_problems(fid: str, files: Mapping[str, bytes]) -> list[str]:
    """What is wrong with the bookkeeping the feature *fid* carries, as its readers
    (`fr.placement.quiet.owner_of`, `fr.placement.merged`) need it (review p7-r4); *files* by
    name below its directory."""
    from fr.settings import SettingsError

    problems: list[str] = []

    def lines(name: str) -> list[str] | None:
        if name not in files:
            return None
        try:
            text = files[name].decode()
        except UnicodeDecodeError:
            problems.append(f"{fid}/{name} is not text")
            return []
        return [line.strip() for line in text.splitlines() if line.strip()]

    owner = lines(paths.FEATURE_OWNER)
    if not owner or len(owner) != 1:
        problems.append(f"{fid}/{paths.FEATURE_OWNER} must hold one branch name")
    else:
        try:
            named = paths.checked_feature_id(owner[0])
        except SettingsError as e:
            problems.append(f"{fid}/{paths.FEATURE_OWNER}: {e}")
        else:
            if named != fid:
                problems.append(
                    f"{fid}/{paths.FEATURE_OWNER} names {owner[0]!r}, whose feature id is {named!r}"
                )
    for name, single in ((paths.FEATURE_BASE, True), (paths.FEATURE_HEADS, False)):
        found = lines(name)
        if found is None:
            continue
        if not found or (single and len(found) != 1):
            problems.append(f"{fid}/{name} must hold {'one commit' if single else 'commits'}")
        problems += [f"{fid}/{name}: {x!r} is not a commit" for x in found if not is_full_sha(x)]
    if MERGE_RECORDS in files:
        try:
            doc = yaml.safe_load(files[MERGE_RECORDS].decode())
        except (yaml.YAMLError, UnicodeDecodeError) as e:
            problems.append(f"{fid}/{MERGE_RECORDS} does not parse: {e}")
        else:
            entries = doc if isinstance(doc, list) else None
            ok = entries is not None and all(
                isinstance(x, dict)
                and isinstance(x.get("merged"), str)
                and is_full_sha(x["merged"].strip())
                and (
                    x.get("head") is None
                    or (isinstance(x["head"], str) and is_full_sha(x["head"].strip()))
                )
                for x in entries
            )
            if not ok:
                problems.append(f"{fid}/{MERGE_RECORDS} is not a list of `merged:` records")
    return problems
