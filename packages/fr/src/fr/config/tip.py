"""The configuration branch's fetched tip, exported to run from (spec
2026-11-19-event-driven-a-la-carte R7; review p3-r2, plan decision
p3-execute-the-exported-tip).

A program fr runs from the configuration space under quiet and stealth runs from a private
directory holding that space's `.fr/` exactly as the freshly fetched, protected tip has it,
never from the configuration checkout, whose state `git status` cannot vouch for (index flags,
`core.fileMode`). The directories are removed by `fr.config.protection.forget()` and at exit.
"""

from __future__ import annotations

import atexit
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fr.config.grants import Grant
    from fr.config.space import ConfigSpace

_OWNER_EXPORTS: dict[Path, Grant] = {}


def _owner_export(space: ConfigSpace, grant: Grant) -> Path:
    """Fresh, literal blobs. Local attributes, filters and replacements cannot rewrite them."""
    import subprocess
    import tempfile

    from fr.config.protection import UncheckedTipError
    from fr.git import git_argv, git_env

    repo = space.product
    sha = grant.sha

    def git(*args: str, stdin: bytes | None = None) -> bytes:
        return subprocess.run(
            git_argv(repo, "--no-replace-objects", *args),
            cwd=repo,
            env=git_env(),
            input=stdin,
            capture_output=True,
            check=True,
        ).stdout

    out = Path(tempfile.mkdtemp(prefix="fr-owner-tip-"))
    try:
        entries: list[tuple[Path, bytes, int]] = []
        for line in git("ls-tree", "-rz", sha, "--", space.prefix).split(b"\0"):
            if not line:
                continue
            info, name = line.split(b"\t", 1)
            mode, kind, oid = info.split()
            path = Path(name.decode())
            if (
                mode not in (b"100644", b"100755")
                or kind != b"blob"
                or ".." in path.parts
                or not path.is_relative_to(space.prefix)
            ):
                raise ValueError("configuration must contain only regular files")
            entries.append((out / path, oid, int(mode, 8) & 0o777))
        data = git("cat-file", "--batch", stdin=b"".join(oid + b"\n" for _, oid, _ in entries))
        start = 0
        for dest, oid, permissions in entries:
            end = data.index(b"\n", start)
            got, kind, size = data[start:end].split()
            start = end + 1
            end = start + int(size)
            if got != oid or kind != b"blob" or data[end : end + 1] != b"\n":
                raise ValueError("incomplete blob")
            dest.parent.mkdir(parents=True, exist_ok=True)
            # A second git name can alias the first on the export filesystem.
            with dest.open("xb") as file:
                file.write(memoryview(data)[start:end])
            dest.chmod(permissions)
            start = end + 1
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        _remove(out)
        raise UncheckedTipError(f"cannot export the authorized configuration at {sha}") from exc
    _OWNER_EXPORTS[out] = grant
    return out


def check_exports(space: ConfigSpace, argv: Sequence[str]) -> None:
    """The strategy identity alone says nothing about an exported installer's grant."""
    if not _OWNER_EXPORTS:
        return
    from fr.config import trust
    from fr.config.protection import UncheckedTipError

    grants = {
        _OWNER_EXPORTS[parent]
        for arg in argv
        for parent in Path(arg).parents
        if parent in _OWNER_EXPORTS
    }
    if grants and (len(grants) != 1 or trust.snapshot(space) not in grants):
        raise UncheckedTipError("the exported program lost its owner authorization; start again")


_EXPORTS: dict[tuple[str, str, str], Path] = {}
"""`(git repo, tip sha, prefix)` -> the private directory holding that tip's `.fr/`."""


def export_checked(
    space: ConfigSpace,
    client: object | None,
    what: str,
    *,
    no_fetch: bool = False,
    command: str | None = None,
) -> Path:
    """A private directory (mode 0700, removed by `forget()` and at exit) holding the
    configuration space's `.fr/` exactly as the freshly fetched, protected tip has it, file
    modes included (`git archive`); a program fr runs from the configuration space runs from
    here, at `<dir>/<space.tree_path(name)>`. The configuration checkout's state never
    matters: index flags (`assume-unchanged`, `skip-worktree`) and `core.fileMode` can hide
    a local edit from `git status`, so fr does not run the working tree at all (security
    review of p3-run-the-checked-tip)."""
    import io
    import subprocess
    import sys
    import tarfile
    import tempfile

    from fr.config import trust
    from fr.config.protection import UncheckedTipError, _git_out, fetch_tip, require_protected

    grant = trust.snapshot(space, no_fetch=no_fetch)
    if grant is not None:
        return _owner_export(space, grant)
    require_protected(space, client, what)
    fetch_tip(space, what, no_fetch=no_fetch, command=command)
    assert space.ref is not None
    repo = space.product if space.placement != "stealth" else space.checkout
    sha = (
        _git_out(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/{space.ref}^{{commit}}")
        or ""
    ).strip()
    if not sha:
        raise UncheckedTipError(f"fr will not {what}: {space.ref} is not in {repo}")
    key = (str(repo), sha, space.prefix)
    if key in _EXPORTS and _EXPORTS[key].is_dir():
        return _EXPORTS[key]
    from fr.git import git_argv, git_env

    done = subprocess.run(
        git_argv(repo, "archive", "--format=tar", sha, "--", space.prefix),
        env=git_env(),
        cwd=repo,
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        raise UncheckedTipError(
            f"fr will not {what}: git could not export {space.prefix} at {space.ref} "
            f"({done.stderr.decode(errors='replace').strip()})"
        )
    out = Path(tempfile.mkdtemp(prefix="fr-config-tip-"))
    out.chmod(0o700)
    try:
        with tarfile.open(fileobj=io.BytesIO(done.stdout)) as tar:
            tar.extractall(out, filter="data")
    except (tarfile.TarError, OSError) as exc:
        _remove(out)
        raise UncheckedTipError(
            f"fr will not {what}: cannot export {space.prefix} at {space.ref}: {exc}"
        ) from exc
    _EXPORTS[key] = out
    print(
        f"fr: {what}: running {space.prefix}/ as {space.ref} has it at {sha[:12]} (the "
        f"configuration checkout's own files are not run)",
        file=sys.stderr,
    )
    return out


def _remove(path: Path) -> None:
    import shutil

    shutil.rmtree(path, ignore_errors=True)


def drop_exports() -> None:
    """Remove every exported tip directory."""
    for path in _EXPORTS.values():
        _remove(path)
    _EXPORTS.clear()
    for path in _OWNER_EXPORTS:
        _remove(path)
    _OWNER_EXPORTS.clear()


atexit.register(drop_exports)
