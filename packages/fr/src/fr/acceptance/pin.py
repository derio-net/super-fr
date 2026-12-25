"""The fr release a scaffolded pipeline installs (spec 2026-11-18-consumer-delivery R9, R10).

A consumer's pipeline used to install fr from `@main`: whatever merged last ran with the
repo's tokens. Now it installs the commit of the release tag of the fr that scaffolded it.
This module resolves that commit, and is the one place that knows the install line's
format, so the scaffold that writes it and `fr acceptance check` that reads it agree.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fr._hosts import without_url_creds
from fr.git import git_env

FR_REPO_URL = "https://github.com/derio-net/super-fr"

# One format, written by the scaffold and read back by `fr acceptance check`.
INSTALL_URL = "git+" + FR_REPO_URL + "@{sha}#subdirectory=packages/fr"
INSTALL_LINE = 'uv tool install "' + INSTALL_URL + '"  # {tag}'
PIN_RE = re.compile(
    r'super-fr@(?P<sha>[0-9a-f]{40})#subdirectory=packages/fr"[^#\n]*?\s#\s*(?P<tag>v\S+)'
)
"""A pinned install line: the commit in the URL and the tag in the comment, with the rest of
a hand-written command (`&& fr --version`, a closing quote) between them on the same line."""

_RC = re.compile(r"^(\d+\.\d+\.\d+)(?:rc(\d+))?$")
_LS_REMOTE_TIMEOUT = 30

LsRemote = Callable[[str], str]


class FrPinError(Exception):
    """The release commit of this fr could not be resolved."""


@dataclass(frozen=True)
class FrPin:
    sha: str
    tag: str

    def install_line(self) -> str:
        return INSTALL_LINE.format(sha=self.sha, tag=self.tag)

    def url(self) -> str:
        return INSTALL_URL.format(sha=self.sha)


def tag_for_version(version: str) -> str:
    """The release tag of `version`: `8.1.5` is `v8.1.5`, `8.1.6rc2` is `v8.1.6-rc.2`."""
    m = _RC.match(version)
    if m and m.group(2):
        return f"v{m.group(1)}-rc.{m.group(2)}"
    return f"v{version}"


def default_ls_remote(tag: str) -> str:
    """`git ls-remote` of the tag and its peeled form, with no credential."""
    try:
        done = subprocess.run(
            [
                "git",
                "ls-remote",
                FR_REPO_URL,
                f"refs/tags/{tag}",
                f"refs/tags/{tag}^{{}}",
            ],
            capture_output=True,
            text=True,
            timeout=_LS_REMOTE_TIMEOUT,
            check=False,
            env=_anonymous_env(),
        )
    except (OSError, subprocess.SubprocessError) as e:
        raise FrPinError(str(e)) from e
    if done.returncode != 0:
        said = without_url_creds(done.stderr.strip())  # `insteadOf` may give the URL a token
        raise FrPinError(said or f"git ls-remote exited {done.returncode}")
    return done.stdout


def _anonymous_env() -> dict[str, str]:
    import os

    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_CONFIG_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def resolve_fr_pin(version: str, *, ls_remote: LsRemote | None = None) -> FrPin:
    """The commit `version`'s release tag names, preferring an annotated tag's peeled line.

    Raises `FrPinError`, naming the tag and the remedy, when the tag cannot be read."""
    tag = tag_for_version(version)
    remedy = (
        f"fr {version} has no release tag {tag} to pin the pipeline to; "
        "check the network and that this fr is a released version, then retry"
    )
    try:
        out = (ls_remote or default_ls_remote)(tag)
    except FrPinError as e:
        raise FrPinError(f"cannot read tag {tag}: {e}; {remedy}") from e
    except Exception as e:  # an injected resolver may raise anything
        raise FrPinError(f"cannot read tag {tag}: {e}; {remedy}") from e
    plain = peeled = None
    for line in out.splitlines():
        sha, _, ref = line.partition("\t")
        sha = sha.strip()
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            continue
        if ref.strip() == f"refs/tags/{tag}^{{}}":
            peeled = sha
        elif ref.strip() == f"refs/tags/{tag}":
            plain = sha
    found = peeled or plain
    if found is None:
        raise FrPinError(f"tag {tag} not found at {FR_REPO_URL}; {remedy}")
    return FrPin(sha=found, tag=tag)


def stale_pin_warning(root: Path, running: str) -> str | None:
    """One warning when a scaffolded pipeline pins an fr older than `running` (R10).

    Reads the install line `INSTALL_LINE` writes, at each CI type's scaffold path. An
    unpinned (`@main`) or absent pipeline, and an equal or newer pin, give None. The remedy
    is `fr acceptance repin` (spec 2026-12-02-consumer-ci-pin R8)."""
    from packaging.version import InvalidVersion, Version

    from fr.acceptance.ci import SCAFFOLD_PATHS

    try:
        current = Version(running)
    except InvalidVersion:
        return None
    oldest: tuple[Version, str, str] | None = None
    for rel in SCAFFOLD_PATHS.values():
        path = root / rel
        try:
            text = path.read_text()
        except OSError, UnicodeDecodeError:
            continue
        for m in PIN_RE.finditer(text):
            try:
                v = Version(m["tag"].lstrip("v"))
            except InvalidVersion:
                continue
            if oldest is None or v < oldest[0]:
                oldest = (v, m["tag"], rel)
    if oldest is None or oldest[0] >= current:
        return None
    return (
        f"{oldest[2]} installs fr {oldest[1]}, older than the running fr {running}; "
        "run `fr acceptance repin` to move the pin"
    )


def _committed_text(root: Path, rel: str) -> str | None:
    """The blob of `rel` at `HEAD`, or the working tree's file when there is no `HEAD`,
    the file is untracked, or git cannot be read; None when neither exists."""
    try:
        done = subprocess.run(
            ["git", "show", f"HEAD:./{rel}"],
            env=git_env(),
            cwd=root,
            capture_output=True,
            check=False,
            timeout=_LS_REMOTE_TIMEOUT,
        )
    except OSError, subprocess.SubprocessError:
        done = None
    if done is not None and done.returncode == 0:
        try:
            return done.stdout.decode("utf-8")
        except UnicodeDecodeError:
            return None
    try:
        return (root / rel).read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return None


def consumer_pipeline_errors(root: Path) -> list[str]:
    """One error per consumer pipeline whose COMMITTED content is version 1 (spec
    2026-12-02-consumer-ci-pin R8): an unpinned install or a shallow checkout.

    The blob at `HEAD` is read, not the working tree, because the CLI-entry gate migrates
    a stale pipeline in place in CI and commits nothing; the working tree stands in only
    when there is no `HEAD` or the file is untracked. Ownership is judged on the same text."""
    from fr.artifacts.pipeline_text import facts_of_file
    from fr.artifacts.registry import artifact_kind

    errors: list[str] = []
    for rel in artifact_kind("consumer-pipeline").all_locators:
        text = _committed_text(root, rel)
        if text is None:
            continue
        facts = facts_of_file(Path(rel), text)
        if facts is None or not facts.owned or facts.version == 2:
            continue
        why = []
        if facts.unpinned:
            why.append("installs fr unpinned")
        if facts.shallow:
            why.append(f"checks out shallow ({', '.join(facts.shallow)})")
        errors.append(
            f"{rel}: {' and '.join(why)}; run `fr migrate artifacts --yes` "
            "(spec 2026-12-02-consumer-ci-pin R8)"
        )
    return errors


def _older_lines(root: Path, running: str) -> list[tuple[Path, list[int]]]:
    """`(path, [line index])` of every install line, in a version-2 consumer pipeline,
    whose own tag is older than `running` (R5). Equal, newer and unreadable tags are
    left out, and so is a version-1 file: moving it is the migration's job."""
    from packaging.version import InvalidVersion, Version

    from fr.artifacts.pipeline_text import facts_of_file
    from fr.artifacts.registry import iter_artifact_paths, read_verbatim

    try:
        current = Version(running)
    except InvalidVersion:
        return []
    found: list[tuple[Path, list[int]]] = []
    for path in iter_artifact_paths(root, "consumer-pipeline"):
        try:
            _bom, text = read_verbatim(path)
        except OSError, UnicodeDecodeError:
            continue
        facts = facts_of_file(path, text)
        if facts is None or not facts.owned or facts.version != 2:
            continue
        older: list[int] = []
        for inst in facts.installs:
            m = PIN_RE.search(facts.lines[inst.index])
            if m is None:
                continue
            try:
                if Version(m["tag"].lstrip("v")) < current:
                    older.append(inst.index)
            except InvalidVersion:
                continue
        if older:
            found.append((path, older))
    return found


def older_pins(root: Path, running: str) -> bool:
    """Whether some consumer pipeline under `root` pins an fr older than `running`."""
    return bool(_older_lines(root, running))


def repin(
    root: Path, running: str | None = None, *, ls_remote: LsRemote | None = None
) -> list[str]:
    """Move every consumer-pipeline install line older than `running` (default: this fr)
    to `running`'s pinned line, and return the repo-relative paths it changed (spec
    2026-12-02-consumer-ci-pin R5, R7).

    The pin never moves backward: an equal or newer tag, and a tag `packaging` cannot
    read, stay byte-identical. The release commit is resolved once, and only when some
    line is older; a failed read raises `FrPinError` before a byte moves. Every new text
    is built first, then each file is written once; a failed write puts back the files
    already written and raises `FrPinError`."""
    from fr.artifacts.pipeline_text import SUPER_FR_LINE
    from fr.artifacts.registry import read_verbatim, split_lines

    if running is None:
        import fr

        running = fr.__version__
    targets = _older_lines(root, running)
    if not targets:
        return []
    pin = resolve_fr_pin(running, ls_remote=ls_remote or default_ls_remote)
    # Only the commit of each super-fr URL and the tag move: the one tag names them all. The
    # command, its flags, what follows the URL, the key, the list marker and anything after the
    # tag stay as they are.
    writes: list[tuple[Path, str]] = []
    for path, indexes in targets:
        bom, text = read_verbatim(path)
        raw = split_lines(text)
        for i in indexes:
            body = raw[i].rstrip("\r\n")
            ending = raw[i][len(body) :]
            m = PIN_RE.search(body)
            if m is None:
                continue
            body = body[: m.start("tag")] + pin.tag + body[m.end("tag") :]
            raw[i] = SUPER_FR_LINE.sub(lambda u: u[0].replace(u["ref"], pin.sha), body) + ending
        new = "".join(raw)
        if new != text:
            writes.append((path, bom + new))
    from fr.artifacts import atomic

    done: list[tuple[Path, bytes]] = []
    for path, new in writes:
        before = path.read_bytes()
        try:
            atomic.write_text_atomic(path, new)
        except OSError as e:
            # A write that fails part-way puts back every file already moved (p2-r3); a
            # restore that fails too is named, never hidden behind a traceback (l-errors-r2).
            stuck: list[str] = []
            for moved_path, old in done:
                try:
                    moved_path.write_bytes(old)
                except OSError:
                    stuck.append(moved_path.relative_to(root).as_posix())
            rel = path.relative_to(root).as_posix()
            if stuck:
                raise FrPinError(
                    f"cannot write {rel}: {e}; these could not be put back and still carry "
                    f"the new pin: {', '.join(stuck)}"
                ) from e
            raise FrPinError(f"cannot write {rel}: {e}; every pipeline was left as it was") from e
        done.append((path, before))
    return [path.relative_to(root).as_posix() for path, _ in writes]
