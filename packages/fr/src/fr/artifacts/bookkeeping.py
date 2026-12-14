"""What fr keeps about a feature itself, beside the feature's artifacts: the branch that owns
it, the product commit it started on, the product heads it has had, and its merge records
(spec 2026-12-12-fr-branch-layout R4, R5).

A caller asks for a value or records one, and never opens the files that hold them
(`tests/unit/test_tripwire_artifact_paths.py`): `feature.yaml` and `after-merge/merged.yaml` in
the clean layout (`fr.artifacts.clean_layout.CleanBookkeeping`), and the four here in the old
one, which only a conversion reads.

`bookkeeping_in(directory)` is for a caller that holds a feature's directory, and
`Layout.bookkeeping(feature)` for one that holds its id. `is_bookkeeping` is for the conversion,
which reads a feature's files by their names.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, Protocol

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
