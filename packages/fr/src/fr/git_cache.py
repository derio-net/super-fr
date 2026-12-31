"""A scoped cache for git answers fr asks many times per command (spec
`2026-11-19-local-suite-cost` R1, §3.A).

One fr command asks `fr.git.remote_name` and `fr.git.remote_default_ref` about
the same repository several times, and each answer costs two to four git
processes. Inside a **scope** (`scope()`, which `fr.cli`'s root group opens around
every command) a repeated question is answered from memory, as long as a
**fingerprint** of everything git read to produce it is unchanged. The
fingerprint is built from `os.stat` alone, never from git: the config files git
reads, the git environment, `packed-refs`, the remote's `HEAD` and every
remote-tracking ref the answer consulted. Any write to those (a fetch, a
`remote set-head`, a config edit, by fr or by anything else) moves a stat, and
the next question goes to git.

Outside a scope (`active()` is None: fr used as a library, a runner's tick, a
test calling the helpers directly) nothing is cached.

What is NEVER cached (`locate` gives None, or `fr.git` declines to store):

- a `GitRefusal`, and a `GitUnavailableError` (it propagates, nothing is stored);
- a root with no repository above it, or a bare repository (no `.git` to read);
- a repository located by `GIT_DIR` / `GIT_COMMON_DIR` in the environment, or
  read with the legacy `GIT_CONFIG` file in the environment;
- a `reftable` repository (its refs are not files this module can stat);
- `extensions.worktreeConfig` (a per-worktree config file the list would miss);
- an `[include]` / `[includeIf]` path that cannot be resolved to a file
  (`%(prefix)/`, `~user/`, an empty or unparseable value), an include chain
  deeper than git's own limit (10), or an `include` key passed through the
  environment. Every other include is FOLLOWED: the included file joins the
  stat'd list whether or not its condition matches (over-invalidating is safe,
  a stale hit is not), and the per-worktree `HEAD` is stat'd so an `onbranch:`
  condition that flips is seen;
- a system config file whose path git would not name (remembered for the process,
  like a path git did name, so a decline costs its git processes once).

A decline is silent by default. `FR_GIT_CACHE_DEBUG=1` writes one stderr line per
decline, `fr git cache: not caching <root>: <why>`, so a cache that never hits can
be explained without a debugger.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ABSENT = ("absent",)
"""The stat of a path that does not exist: its appearance is a change too."""

_CACHE: ContextVar[dict[Any, Any] | None] = ContextVar("fr_git_cache", default=None)

_UNKNOWN = "unknown"

DEBUG_ENV = "FR_GIT_CACHE_DEBUG"
"""Truthy: each decline writes one stderr line naming why (`decline`)."""

_SYSTEM_MEMO: dict[tuple[str | None, ...], str] = {}
"""The system config path git names, per git binary and environment, for the process.

The path is compiled into the git binary (its prefix), so one answer serves every
scope; `GIT_CONFIG_NOSYSTEM` / `GIT_CONFIG_SYSTEM` are read before this memo is."""

MAX_INCLUDE_DEPTH = 10
"""git's own `MAX_INCLUDE_DEPTH`: a deeper chain (a cycle, say) declines."""

_SECTION = re.compile(r'^\s*\[\s*([A-Za-z0-9.-]+)\s*(?:"((?:[^"\\\n]|\\.)*)")?\s*\](.*)$')
_KEY = re.compile(r"^\s*([A-Za-z][A-Za-z0-9-]*)\s*(=\s*(.*))?$")
_ESCAPES = {"n": "\n", "t": "\t", "b": "\b", "\\": "\\", '"': '"'}

_WORKTREE_CONFIG = re.compile(r"worktreeconfig", re.IGNORECASE)


@contextmanager
def scope() -> Iterator[None]:
    """Open a fresh cache for the duration of the block; nested scopes do not share."""
    token = _CACHE.set({})
    try:
        yield
    finally:
        _CACHE.reset(token)


def active() -> dict[Any, Any] | None:
    """The open scope's cache, or None outside any scope."""
    return _CACHE.get()


@dataclass(frozen=True)
class Located:
    """Where a repository's state lives, read without git."""

    git_dir: Path
    common_dir: Path
    config_files: tuple[Path, ...]
    """Every config file git reads for this repository (present or not)."""


def locate(root: Path) -> Located | None:
    """The repository *root* sits in, or None when the cache must not apply."""
    if os.environ.get("GIT_DIR") or os.environ.get("GIT_COMMON_DIR"):
        decline(root, "GIT_DIR or GIT_COMMON_DIR is set in the environment")
        return None
    if os.environ.get("GIT_CONFIG"):
        decline(root, "the legacy GIT_CONFIG file is set in the environment")
        return None
    try:
        here = Path(root).resolve()
    except OSError as e:
        decline(root, f"the root does not resolve ({e})")
        return None
    git_dir = _find_git_dir(here)
    if git_dir is None:
        decline(root, "no plain .git directory or gitdir: file above it")
        return None
    common = git_dir
    commondir = git_dir / "commondir"
    if commondir.is_file():
        try:
            common = (git_dir / commondir.read_text().strip()).resolve()
        except OSError as e:
            decline(root, f"its commondir is unreadable ({e})")
            return None
    if (common / "reftable").exists():
        decline(root, "a reftable repository")
        return None
    system = _system_config(here)
    if system == _UNKNOWN:
        decline(root, "git would not name its system config path")
        return None
    if _env_includes():
        decline(root, "an include key is passed through the environment")
        return None
    roots = (*((Path(system),) if system else ()), *_global_configs(), common / "config")
    files: list[Path] = []
    for path in roots:
        why = _visit_config(path, 0, files)
        if why is not None:
            decline(root, why)
            return None
    return Located(git_dir=git_dir, common_dir=common, config_files=tuple(files))


def decline(root: Path, why: str) -> None:
    """Name *why* the cache declines *root* on stderr, when `DEBUG_ENV` is truthy."""
    if _truthy(os.environ.get(DEBUG_ENV, "")):
        print(f"fr git cache: not caching {root}: {why}", file=sys.stderr)


def head_target(located: Located, remote: str) -> str | None:
    """The branch `refs/remotes/<remote>/HEAD` names, read from its loose file, or None."""
    try:
        text = (located.common_dir / "refs" / "remotes" / remote / "HEAD").read_text()
    except OSError:
        return None
    prefix = f"ref: refs/remotes/{remote}/"
    line = text.strip()
    return (line.removeprefix(prefix) or None) if line.startswith(prefix) else None


def _visit_config(path: Path, depth: int, files: list[Path]) -> str | None:
    """Add *path* and every file it includes to *files*; the reason the cache must
    decline, or None when it may apply."""
    files.append(path)
    try:
        text = path.read_text(errors="replace")
    except FileNotFoundError:
        return None
    except OSError as e:
        return f"config file {path} is unreadable ({e})"
    if _WORKTREE_CONFIG.search(text):
        return f"extensions.worktreeConfig may be set in {path}"
    included = _include_paths(text)
    if included is None:
        return f"an include in {path} is spelled in a form this reader does not parse"
    for raw in included:
        target = _resolve_include(raw, path)
        if target is None:
            return f"include path {raw!r} in {path} is not a concrete file"
        if depth + 1 > MAX_INCLUDE_DEPTH:
            return f"the include chain through {path} is deeper than {MAX_INCLUDE_DEPTH}"
        why = _visit_config(target, depth + 1, files)
        if why is not None:
            return why
    return None


def _include_paths(text: str) -> list[str] | None:
    """Every `include.path` / `includeIf.<cond>.path` value in *text*, or None when
    an include section or value is spelled in a form this reader does not parse."""
    found: list[str] = []
    section: str | None = None
    for line in text.splitlines():
        header = _SECTION.match(line)
        if header:
            name, sub, line = header.group(1).lower(), header.group(2), header.group(3)
            if name.startswith("include"):
                if not ((name == "include" and sub is None) or (name == "includeif" and sub)):
                    return None
                section = "include"
            else:
                section = name
            if not line.strip():
                continue
        elif line.lstrip().startswith("["):
            if "include" in line.lower():
                return None
            section = None
            continue
        if section != "include":
            continue
        stripped = line.strip()
        if not stripped or stripped[0] in "#;":
            continue
        key = _KEY.match(stripped)
        if key is None:
            return None
        if key.group(1).lower() != "path":
            continue
        value = _parse_value(key.group(3)) if key.group(2) is not None else None
        if not value:
            return None
        found.append(value)
    return found


def _parse_value(raw: str) -> str | None:
    """A config value as git reads it (quotes, escapes, comments), or None."""
    out: list[str] = []
    pending = ""
    quoted = False
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == "\\":
            escaped = _ESCAPES.get(raw[i + 1]) if i + 1 < len(raw) else None
            if escaped is None:
                return None  # a continuation line or an unknown escape
            out.append(pending + escaped)
            pending = ""
            i += 2
            continue
        if c == '"':
            quoted = not quoted
        elif not quoted and c in "#;":
            break
        elif not quoted and c.isspace():
            pending += c
        else:
            out.append(pending + c)
            pending = ""
        i += 1
    return None if quoted else "".join(out)


def _resolve_include(raw: str, including: Path) -> Path | None:
    """An include path as git resolves it, or None when it is not a concrete file."""
    if "%(" in raw:
        return None
    if raw.startswith("~/"):
        home = os.environ.get("HOME")
        if not home:
            return None
        return Path(home) / raw[2:]
    if raw.startswith("~"):
        return None
    target = Path(raw)
    return target if target.is_absolute() else including.parent / target


def fingerprint(
    located: Located, remote: str | None, ref_names: tuple[str, ...]
) -> tuple[Any, ...]:
    """What the answer depends on, as `os.stat` sees it. Starts no process."""
    common = located.common_dir
    paths = [
        *located.config_files,
        # The per-worktree HEAD: an `includeIf "onbranch:..."` follows it.
        located.git_dir / "HEAD",
        common / "packed-refs",
        # `git remote` also lists the legacy remotes/ and branches/ entries.
        common / "remotes",
        common / "branches",
    ]
    if remote is not None:
        base = common / "refs" / "remotes" / remote
        paths.append(base / "HEAD")
        paths.extend(base / name for name in ref_names)
    env = tuple(
        sorted(
            (k, v)
            for k, v in os.environ.items()
            if k.startswith("GIT_") or k in ("HOME", "XDG_CONFIG_HOME")
        )
    )
    return (env, tuple((str(p), _stat(p)) for p in paths))


def _stat(path: Path) -> tuple[Any, ...]:
    try:
        st = os.stat(path)
    except OSError:
        return ABSENT
    return (st.st_mtime_ns, st.st_ctime_ns, st.st_size, st.st_ino)


def _looks_like_git_dir(path: Path) -> bool:
    return (path / "HEAD").is_file() and (path / "objects").is_dir() and (path / "refs").is_dir()


def _find_git_dir(here: Path) -> Path | None:
    """The git dir git's discovery would open from *here*, or None.

    Stops where git does (`GIT_CEILING_DIRECTORIES`) and gives None for a bare
    repository or anything that is not a plain `.git` directory or `gitdir:` file.
    """
    from fr.git import _ceiling_directories

    ceilings = _ceiling_directories()
    for candidate in (here, *here.parents):
        if candidate != here and candidate in ceilings:
            return None
        dot = candidate / ".git"
        if dot.is_dir():
            return dot.resolve()
        if dot.is_file():
            try:
                line = dot.read_text().strip()
            except OSError:
                return None
            if not line.startswith("gitdir:"):
                return None
            target = Path(line.removeprefix("gitdir:").strip())
            if not target.is_absolute():
                target = candidate / target
            try:
                resolved = target.resolve()
            except OSError:
                return None
            return resolved if resolved.is_dir() else None
        if dot.exists() or _looks_like_git_dir(candidate):
            return None
    return None


def _truthy(value: str) -> bool:
    return value.strip().lower() not in ("", "0", "false", "no", "off")


def _system_config(here: Path) -> str:
    """The system config path, "" for none, or `_UNKNOWN`. Asked of git once per process
    for each git binary (`_SYSTEM_MEMO`), whatever the answer."""
    if _truthy(os.environ.get("GIT_CONFIG_NOSYSTEM", "")):
        return ""
    configured = os.environ.get("GIT_CONFIG_SYSTEM")
    if configured is not None:
        return configured or _UNKNOWN
    binary = shutil.which("git")
    key = (
        os.path.realpath(binary) if binary else None,
        os.environ.get("GIT_EXEC_PATH"),
        os.environ.get("PREFIX"),
    )
    if key in _SYSTEM_MEMO:
        return _SYSTEM_MEMO[key]
    found = _ask_system_config(here)
    # `_UNKNOWN` is remembered too: asking again would repeat the same git processes
    # (and, for a git that hangs, the same timeout) on every question (l-errors-r2).
    _SYSTEM_MEMO[key] = found
    return found


def _ask_system_config(here: Path) -> str:
    from fr.git import GitUnavailableError, git_answer

    try:
        listed = git_answer(here, "config", "--system", "--list", "--show-origin")
        for line in listed.stdout.splitlines():
            if line.startswith("file:"):
                return line.removeprefix("file:").partition("\t")[0]
        missing = re.search(r"unable to read config file '([^']+)'", listed.stderr)
        if missing:
            return missing.group(1)
        named = git_answer(here, "var", "GIT_CONFIG_SYSTEM")
    except GitUnavailableError:
        return _UNKNOWN
    path = named.stdout.strip()
    return path if named.returncode == 0 and path else _UNKNOWN


def _global_configs() -> tuple[Path, ...]:
    configured = os.environ.get("GIT_CONFIG_GLOBAL")
    if configured:
        return (Path(configured),)
    home = Path(os.environ.get("HOME") or Path.home())
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else home / ".config"
    return (base / "git" / "config", home / ".gitconfig")


def _env_includes() -> bool:
    """An `include.*` / `includeIf.*` key passed through the environment."""
    if "include" in os.environ.get("GIT_CONFIG_PARAMETERS", "").lower():
        return True
    return any(
        k.startswith("GIT_CONFIG_KEY_") and v.strip().lower().startswith("include")
        for k, v in os.environ.items()
    )


# --- read-only git questions answered once per state (#2354) --------------------------------
#
# A command asks git the same read-only question many times: where the repository is, what a
# ref or HEAD names, what the config says, what a commit holds. Inside a scope `answer` runs
# such a question once and answers it again while a stamp of everything it read is unchanged:
# the fingerprint above (config files, git environment, HEAD, packed-refs), plus the loose
# ref files the question names (HEAD's branch too), the directories `for-each-ref` lists, and
# for history (`rev-list`, `merge-base`, `log`) the shallow file, the grafts and the replace
# refs. A write by fr or anything else moves a stat. An object id names what never changes. A
# question with input, an exit above 1 (git could not answer) and anything not listed here
# always go to git.

_OBJECT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_PEELED = re.compile(r"(?P<name>[^:^~]+)(?:\^\{(?:commit|tree)\}|:[^\n]*)?")
_LOCATION = frozenset({
    "--show-toplevel", "--absolute-git-dir", "--git-dir", "--git-common-dir",
    "--is-inside-work-tree", "--is-bare-repository", "--show-cdup", "--show-prefix",
})  # fmt: skip
_QUIET = frozenset(
    {"--verify", "--quiet", "-q", "--end-of-options", "--symbolic-full-name", "--abbrev-ref"}
)
_IMMUTABLE_VERBS = frozenset({"ls-tree", "cat-file", "rev-list", "merge-base", "show", "log"})
_PEOPLE = re.compile(r"%(?:a[nNeElLdDrti]|c[nNeElL])|%\(describe|--use-mailmap|--mailmap|--date")


def _name_paths(located: Located, name: str) -> list[Any] | None:
    """The files *name* (HEAD, a full ref, an object id; peeled or with `:path`) is read from,
    or None for a name git would look up by its own rules (a short name)."""
    found = _PEELED.fullmatch(name)
    if found is None:
        return None
    base = found["name"]
    if _OBJECT_ID.fullmatch(base):
        return []
    if base == "HEAD":
        head = located.git_dir / "HEAD"
        try:
            text = head.read_text().strip()
        except OSError:
            return [head]
        target = text.removeprefix("ref: ")
        return [head, located.common_dir / target] if target != text else [head]
    if base.startswith("refs/") and ".." not in base:
        return [located.common_dir / base]
    return None


def _history(located: Located) -> list[Any]:
    common = located.common_dir
    return [common / "shallow", common / "info" / "grafts", ("tree", common / "refs" / "replace")]


def _watch(located: Located, args: tuple[str, ...]) -> list[Any] | None:
    """What *args* reads besides the fingerprint, or None when `answer` does not keep it."""
    if not args:
        return None
    verb, rest = args[0], args[1:]
    flags = [a for a in rest if a.startswith("-")]
    names = [a for a in rest if not a.startswith("-")]
    if verb == "rev-parse":
        if rest and all(a in _LOCATION for a in rest):
            return []
        if len(names) == 1 and all(a in _QUIET for a in flags):
            return _name_paths(located, names[0])
        return None
    if verb == "symbolic-ref":
        if names == ["HEAD"] and all(a in ("--quiet", "-q", "--short") for a in flags):
            return [located.git_dir / "HEAD"]
        return None
    if verb == "remote":
        if not names or names[0] == "get-url" and len(names) == 2:
            if all(a in ("--push", "--all") for a in flags):
                return []
        return None
    if verb == "config":
        if len(names) == 1 and all(a in ("--get", "--bool", "--int", "--path") for a in flags):
            return []
        return None
    if verb == "for-each-ref":
        if names and all(n.startswith("refs/") and ".." not in n for n in names):
            if all(a.startswith(("--format=", "--count=", "--sort=")) for a in flags):
                return [("tree", located.common_dir / n.rstrip("/")) for n in names]
        return None
    if verb == "cat-file" and flags and all(a.startswith("--batch") for a in flags) and not names:
        return _history(located)  # its input is checked by `_batch_of_ids`
    if verb in _IMMUTABLE_VERBS:
        return _of_history(located, verb, rest, flags, names)
    return None


def _batch_of_ids(args: tuple[str, ...], given: str | bytes) -> bool:
    """`cat-file --batch` (or `--batch-check`) whose every line is an object id, peeled or
    with `:path`: what it prints never changes."""
    if args[0] != "cat-file" or not all(a.startswith("--batch") for a in args[1:]) or not args[1:]:
        return False
    text = given.decode("utf-8", "surrogateescape") if isinstance(given, bytes) else given
    for line in text.splitlines():
        found = _PEELED.fullmatch(line)
        if found is None or not _OBJECT_ID.fullmatch(found["name"]):
            return False
    return True


def _of_history(
    located: Located, verb: str, rest: tuple[str, ...], flags: list[str], names: list[str]
) -> list[Any] | None:
    """`ls-tree`, `cat-file`, `show`, `rev-list`, `merge-base` and `log` of object ids or HEAD,
    with no path filter, nothing that reads a person's name through the mailmap, and nothing
    `log` would read from the working tree."""
    if "--" in rest:
        if verb != "rev-list" or rest[-1] != "--":
            return None
        names = [n for n in names if n != "--"]
    if any(_PEOPLE.search(a) for a in flags) or any(a in ("--all", "--stdin") for a in flags):
        return None
    if verb in ("show", "log") and not all(
        a.startswith(("--format=", "--pretty=", "--grep=", "--max-count=", "-n", "--first-parent"))
        or a in ("-1", "-s", "--no-patch", "--no-walk")
        for a in flags
    ):
        return None
    if verb in ("ls-tree", "cat-file") and not all(
        a in ("-r", "-z", "--full-tree", "--name-only", "-e", "-t", "-s", "-p", "-d") for a in flags
    ):
        return None
    if verb == "log" and not names:
        names = ["HEAD"]
    if not names:
        return None
    watched: list[Any] = _history(located)
    for name in names:
        if verb in ("ls-tree", "cat-file") and name in ("commit", "tree", "blob"):
            continue
        paths = _name_paths(located, name.lstrip("^"))
        if paths is None:
            return None
        watched += paths
    return watched


def _stamp(located: Located, watched: list[Any]) -> tuple[Any, ...]:
    parts: list[Any] = []
    for item in watched:
        if isinstance(item, tuple):
            parts.append(_tree_stamp(item[1]))
        else:
            parts.append((str(item), _stat(item)))
    return (fingerprint(located, None, ()), tuple(parts))


def _tree_stamp(top: Path) -> tuple[Any, ...]:
    """Every directory and file below *top*, as `os.stat` sees them."""
    found: list[Any] = [(str(top), _stat(top))]
    stack = [top]
    while stack:
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for entry in entries:
            found.append((entry.path, _stat(Path(entry.path))))
            if entry.is_dir(follow_symlinks=False):
                stack.append(Path(entry.path))
    return tuple(sorted(found))


_LOCATING: ContextVar[bool] = ContextVar("fr_git_cache_locating", default=False)
_NOWHERE = Located(git_dir=Path("/nonexistent"), common_dir=Path("/nonexistent"), config_files=())
"""A repository nowhere: `_watch` over it says whether a question is one this cache keeps."""
_VERBS = frozenset({"rev-parse", "symbolic-ref", "remote", "config", "for-each-ref"}) | (
    _IMMUTABLE_VERBS
)


def answer(
    root: Path,
    args: tuple[str, ...],
    ask: Any,
    variant: str = "",
    given: str | bytes | None = None,
) -> Any:
    """`ask()` (a `subprocess.CompletedProcess` of git *args* in *root*), or, inside a scope,
    the answer it gave while nothing it read has changed. A copy is returned each time.
    *variant*: what else the caller's answer depends on (how it decodes the output). *given*:
    git's input, kept only for `cat-file --batch` of object ids. A leading `-C <dir>` is the
    question asked in *dir*."""
    import subprocess

    while len(args) > 2 and args[0] == "-C":
        root, args = Path(root) / args[1], args[2:]
    cache = active()
    if cache is None or not args or args[0] not in _VERBS or _LOCATING.get():
        return ask()  # locating asks git for its system config: that question goes to git
    if given is not None and not _batch_of_ids(args, given):
        return ask()
    if _watch(_NOWHERE, args) is None:  # a question this cache never keeps: locate nothing
        return ask()
    token = _LOCATING.set(True)
    try:
        located = locate(root)
    finally:
        _LOCATING.reset(token)
    watched = _watch(located, args) if located is not None else None
    if located is None or watched is None:
        return ask()
    key = ("answer", located.git_dir, Path(root).resolve(), args, variant, given)
    before = _stamp(located, watched)
    hit = cache.get(key)
    if hit is not None and hit[0] == before:
        done = hit[1]
        return subprocess.CompletedProcess(done.args, done.returncode, done.stdout, done.stderr)
    done = ask()
    again = _watch(located, args)
    if done.returncode in (0, 1) and again == watched and _stamp(located, watched) == before:
        cache[key] = (before, done)
        return subprocess.CompletedProcess(done.args, done.returncode, done.stdout, done.stderr)
    return done
