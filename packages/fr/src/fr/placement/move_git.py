"""What `fr placement move` and `fr placement migrate-branch` ask of git, and what they never
copy (spec 2026-11-04-repo-feature-settings R27): a link, another repository's commit, a file
that is not fr's, a path that leaves its directory. Read from commits, in bytes, never from a
working tree."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Final

from fr._hosts import without_url_creds
from fr.artifacts import paths
from fr.git import git_argv, git_env
from fr.placement import forms
from fr.settings import SettingsError

_ZERO: Final = "0" * 40
File = tuple[str, bytes]
"""(mode, content) of a file, as git holds it."""


class MoveError(SettingsError):
    """A move refused (exit 2); the state file keeps what was done."""


def _git(
    root: Path,
    *args: str,
    data: bytes | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = True,
) -> bytes:
    done = subprocess.run(
        git_argv(root, *args),
        cwd=root,
        input=data,
        capture_output=True,
        timeout=120,
        env=git_env({"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}, env),
        check=False,
    )
    if check and done.returncode != 0:
        why = without_url_creds(done.stderr.decode(errors="replace").strip())
        raise MoveError(f"fr placement move: `git {' '.join(args)}` failed: {why}")
    return done.stdout


def _ok(root: Path, *args: str) -> bool:
    return (
        subprocess.run(
            git_argv(root, *args), cwd=root, env=git_env(), capture_output=True, check=False
        )
    ).returncode == 0


def _sha(root: Path, rev: str) -> str | None:
    out = _git(root, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}", check=False)
    return out.decode().strip() or None


def _tree(root: Path, commit: str, prefix: str = "") -> dict[str, tuple[str, str]]:
    """path -> (mode, blob) of every file at *commit*, below *prefix* when given."""
    argv = ["ls-tree", "-r", "-z", "--full-tree", commit]
    if prefix:
        argv += ["--", prefix]
    out: dict[str, tuple[str, str]] = {}
    for entry in _git(root, *argv).split(b"\0"):
        if not entry:
            continue
        meta, _, name = entry.partition(b"\t")
        mode, kind, sha = meta.decode().split()
        if kind in ("blob", "commit"):
            out[os.fsdecode(name)] = (mode, sha)
    return out


LINK_MODES: Final = {"120000": "a symlink", "160000": "a submodule (gitlink)"}
"""Tree entries a move never copies: a symlink's target could be anything on the host
(`~/.ssh/...`), and a gitlink is another repository. Refused, naming the path."""


def refuse_links(entries: Mapping[str, tuple[str, str]], where: str) -> None:
    for path, (mode, _) in sorted(entries.items()):
        if mode in LINK_MODES:
            raise MoveError(
                f"fr placement move: refused: {path} in {where} is {LINK_MODES[mode]}; fr "
                "copies only regular files (a link could read or write outside the repo)"
            )


_HFS_IGNORABLE: Final = frozenset(
    [*range(0x200C, 0x2010), *range(0x202A, 0x202F), *range(0x206A, 0x2070), 0xFEFF]
)
"""Codepoints HFS+ ignores in a name (git's `is_hfs_dotgit` list): `.g\u200cit` IS `.git`."""
_GIT_NAMES: Final = frozenset({".git", ".gitmodules", ".gitattributes", ".gitignore"})
"""The names git itself acts on in a tree: the repository, its submodules, its
attributes (filters and diff drivers), its ignore rules. `.gitkeep` is a plain file,
and fr's acceptance tree carries one (`docs/acceptance/features/.gitkeep`), so it stays."""
_NTFS_SHORT: Final = re.compile(r"(?:git|gitmod|gitatt|gitign)~\d+|gi[0-9a-f]{4}~\d+")
"""NTFS 8.3 short names git refuses for those (`git~1`, `gitmod~1`, and the hashed
`gi7eba~1` forms)."""


def git_like(component: str) -> bool:
    """Is one path component `.git`, `.gitmodules` or `.gitattributes` on SOME
    filesystem? Read as git's `verify_path` reads it (review p7-r5, security
    follow-up): NFC-normalised, HFS-ignorable codepoints removed, trailing dots and
    spaces stripped (NTFS), casefolded (APFS, HFS+, NTFS); and the NTFS short names.
    A component holding `:` is refused outright: on NTFS `.git::$INDEX_ALLOCATION` and
    `.gitattributes:s` are alternate streams of the real names, and no fr artifact name
    needs a colon."""
    import unicodedata

    if ":" in component:
        return True
    name = unicodedata.normalize("NFC", component)
    name = "".join(ch for ch in name if ord(ch) not in _HFS_IGNORABLE)
    name = name.rstrip(". ").casefold()
    return name in _GIT_NAMES or bool(_NTFS_SHORT.fullmatch(name))


def foreign(rel: str) -> bool:
    """Is *rel* (a repo-layout path) something other than an fr artifact? An allowlist
    first: only paths `paths.placement_bound` names, matched exactly and case-sensitively,
    are fr's to copy. Then, on top of it, never one with a `.git`-like component in any
    spelling a filesystem would honour (`git_like`): `.gitattributes`, `.GIT/hooks/`,
    `git~1/`, which configure git rather than holding fr state."""
    parts = PurePosixPath(rel).parts
    return (
        not paths.placement_bound(rel)
        or paths.control_character(rel)
        or any(git_like(p) for p in parts)
    )


def refuse_foreign(rels: Iterable[str], where: str) -> None:
    """Refuse (exit 2, before anything is written) when *where* holds a path that is not an
    fr artifact (review p7-r5): whoever can push to `fr` or a tracking repo must not be able
    to plant `.github/workflows/x.yml` or `.gitattributes` in the product checkout."""
    bad = sorted({r for r in rels if foreign(r)})
    if bad:
        listed = ", ".join(forms.plain(r) for r in bad[:5]) + (" ..." if len(bad) > 5 else "")
        raise MoveError(
            f"fr placement move: refused: {where} holds {listed}, which "
            f"{'is not an fr artifact' if len(bad) == 1 else 'are not fr artifacts'} (fr "
            "copies only its own placement-bound artifacts, never a file git acts on); "
            "nothing was written"
        )


def _blobs(root: Path, shas: Sequence[str]) -> dict[str, bytes]:
    """sha -> bytes, in one `git cat-file --batch`."""
    wanted = list(dict.fromkeys(shas))
    if not wanted:
        return {}
    raw = _git(root, "cat-file", "--batch", data="".join(f"{s}\n" for s in wanted).encode())
    out: dict[str, bytes] = {}
    pos = 0
    for sha in wanted:
        end = raw.index(b"\n", pos)
        header = raw[pos:end].decode().split()
        size = int(header[2])
        out[sha] = raw[end + 1 : end + 1 + size]
        pos = end + 1 + size + 1
    return out


def _files(
    root: Path, commit: str, prefix: str = "", keep: Callable[[str], bool] | None = None
) -> dict[str, tuple[str, bytes]]:
    """Every file (*keep*-filtered) at *commit*, read from git, never the working tree; a
    symlink or gitlink among them refuses (`refuse_links`)."""
    tree = {p: v for p, v in _tree(root, commit, prefix).items() if keep is None or keep(p)}
    refuse_links(tree, f"{root} at {commit[:12]}")
    data = _blobs(root, [b for _, b in tree.values()])
    return {p: (mode, data[b]) for p, (mode, b) in tree.items()}


def _hash(root: Path, data: bytes) -> str:
    return _git(root, "hash-object", "-w", "--stdin", data=data).decode().strip()


def _commit_tree(
    root: Path,
    parent: str | None,
    removals: Sequence[str],
    additions: Mapping[str, tuple[str, bytes]],
    message: str,
    date: str | None,
) -> str:
    """A commit of *parent*'s tree with *removals* dropped and *additions* written, built
    in a private index (no checkout is touched). Git is given each name up to a NUL, the one
    byte that no name holds: a name with a newline in it is one name, never a second entry."""
    held = [p for p in (*removals, *additions) if "\0" in p]
    if held:
        raise MoveError(f"fr placement move: refused: {forms.plain(held[0])} holds a NUL")
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        if parent:
            _git(root, "read-tree", parent, env=env)
        else:
            _git(root, "read-tree", "--empty", env=env)
        rows = [f"0 {_ZERO}\t{p}\0" for p in removals]
        rows += [f"{mode} {_hash(root, data)}\t{p}\0" for p, (mode, data) in additions.items()]
        if rows:
            _git(root, "update-index", "-z", "--index-info", data="".join(rows).encode(), env=env)
        tree = _git(root, "write-tree", env=env).decode().strip()
    dated = {"GIT_COMMITTER_DATE": date, "GIT_AUTHOR_DATE": date} if date else {}
    argv = ["commit-tree", tree, *(["-p", parent] if parent else []), "-F", "-"]
    return _git(root, *argv, data=message.encode(), env=dated).decode().strip()


def inside(base: Path, rel: str) -> Path:
    """`base / rel`, refused unless it stays inside *base*: a relative path with no `..`,
    no component from *base* down to it a symlink (lstat), and resolving below *base*.
    The ONE check every write and unlink of a move or `fr placement migrate-branch` takes
    (defence in depth: each lands in its one feature root, or the workspace)."""
    path = base / rel
    if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise MoveError(f"fr placement move: refused: {rel!r} is not a path inside {base}")
    walk = Path(base)
    for part in Path(rel).parts:
        walk = walk / part
        if walk.is_symlink():
            raise MoveError(
                f"fr placement move: refused: {walk} is a symlink; fr writes nothing through "
                "a link (it could land outside the repo)"
            )
    real, top = path.resolve(), base.resolve()
    if real != top and not real.is_relative_to(top):
        raise MoveError(f"fr placement move: refused: {rel!r} leaves {base}")
    return path
