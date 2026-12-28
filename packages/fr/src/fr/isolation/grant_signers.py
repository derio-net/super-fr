"""Who may sign a worker grant: `.fr/worker-signers` on the protected `fr-config` tip.

Spec 2026-12-batch-cloud-worker-adoption R2, R17, "Who may sign". One line per signer,
in OpenSSH's allowed-signers format, limited to the grant namespace:

    operator namespaces="fr-worker-grant" ssh-ed25519 AAAA...

The accepted shape is `SHAPE`, the one statement of it (the shell guard must accept exactly
the same files). A line of any other shape, a character outside it anywhere, a wildcard
name or a name used twice refuses the whole file. Adding a signer (the S4 Router, say) is
one reviewed line on `fr-config`.

`verified` is what adopting a checkout reads: the repo from the origin (a github.com URL,
or in a Cloud session a loopback proxy URL ending in `owner/name`), its own fetch of
`fr-config`, the branch's rules and tip read from github.com alone (`trust.GithubRules`,
never a service declaration or an owner snapshot), and the fetched commit must be that tip.
`fr.config.protection.fetch_tip` is not used: it keys on the whole URL path, which behind a
proxy names the wrong repo. The fetch lands in a private ref, and the tracking ref moves only
to the verified tip, so a refused list is never stored. `fetched` is the offline read of the
last fetched tip, for checks that make no network call. Every read ignores replace refs and
takes only a regular file. Grants work under the quiet placement only.
"""

from __future__ import annotations

import base64
import binascii
import re
import secrets
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

from fr.config.space import CONFIG_BRANCH, rel
from fr.git import git_env
from fr.isolation.branchrefs import run_network
from fr.isolation.grant import NAMESPACE, repo_of
from fr.isolation.runner import Runner, subprocess_runner
from fr.isolation.types import IsolationError

FILE: Final = rel("worker-signers")
_NO_REPLACE: Final = "--no-replace-objects"
TRACKING_REF: Final = f"refs/remotes/origin/{CONFIG_BRANCH}"
_TIMEOUT_S: Final = 30
_KEY_TYPES: Final = (
    "ssh-ed25519",
    "sk-ssh-ed25519@openssh.com",
    "ecdsa-sha2-nistp256",
    "ecdsa-sha2-nistp384",
    "ecdsa-sha2-nistp521",
    "sk-ecdsa-sha2-nistp256@openssh.com",
    "ssh-rsa",
)
SHAPE: Final = (
    "only printable ASCII (0x20-0x7E) and LF; split on LF, each line is empty, a comment "
    f'starting with `#`, or exactly `<name> namespaces="{NAMESPACE}" <key type> <base64 key>` '
    "with single spaces"
)
"""The accepted shape of the signer file, stated once."""
_LINE = re.compile(
    rf'(?P<name>\S+) namespaces="{re.escape(NAMESPACE)}" '
    rf"(?P<type>{'|'.join(map(re.escape, _KEY_TYPES))}) (?P<blob>[A-Za-z0-9+/]+={{0,2}})"
)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@+-]*")
_WILDCARD = re.compile(r"[*?,!]")
_LOOPBACK: Final = frozenset({"127.0.0.1", "localhost", "::1"})


def _key_holds(kind: str, blob: str) -> bool:
    """The base64 key blob decodes and names its own type first."""
    try:
        raw = base64.b64decode(blob, validate=True)
    except binascii.Error, ValueError:
        return False
    size = int.from_bytes(raw[:4], "big")
    return raw[4 : 4 + size] == kind.encode()


def parse(text: str) -> dict[str, str]:
    """name -> its whole line, for a file of exactly `SHAPE`."""
    for at, char in enumerate(text):
        if char != "\n" and not " " <= char <= "~":
            raise IsolationError(
                f"{FILE} line {text.count(chr(10), 0, at) + 1} holds {char!r}, and the file "
                f"must be {SHAPE}; fr reads no signer from it"
            )
    found: dict[str, str] = {}
    for number, line in enumerate(text.split("\n"), 1):
        if not line or line.startswith("#"):
            continue
        m = _LINE.fullmatch(line)
        if m is None or not _key_holds(m["type"], m["blob"]):
            raise IsolationError(
                f"{FILE} line {number} is not of the shape {SHAPE}; fr reads no signer from it"
            )
        name = m["name"]
        if _WILDCARD.search(name):
            raise IsolationError(f"{FILE} line {number} names a wildcard signer ({name!r})")
        if not _NAME.fullmatch(name):
            raise IsolationError(f"{FILE} line {number}: {name!r} is not a signer name")
        if name in found:
            raise IsolationError(f"{FILE} names the signer {name!r} twice")
        found[name] = line
    if not found:
        raise IsolationError(f"{FILE} lists no signer")
    return found


def _out(run: Runner, root: Path, *args: str) -> str | None:
    done = run(["git", *args], cwd=root, timeout=_TIMEOUT_S)
    return done.stdout if done.returncode == 0 else None


def origin_repo(root: Path, env: Mapping[str, str], run: Runner = subprocess_runner) -> str | None:
    """`owner/name` of *root*'s origin: a github.com URL (`trust.origin`), or, in a Cloud
    session only, a loopback URL whose path ends in `owner/name` (a Cloud git proxy). None
    for anything else, and for an origin that a URL rewrite or a second URL changes."""
    from fr import cloud
    from fr.config import trust

    found = trust.origin(root)
    if found is not None:
        return found
    if not cloud.detect(env):
        return None
    url = (_out(run, root, "remote", "get-url", "--all", "origin") or "").rstrip("\n")
    raw = (_out(run, root, "config", "--get-all", "remote.origin.url") or "").rstrip("\n")
    if not url or url != raw or "\n" in url:
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or host not in _LOOPBACK:
        return None
    return repo_of(url)


def _placement(root: Path, run: Runner, *, fetch: bool = False) -> str | None:
    """`stealth` when the checkout's marker says so, else what the fetched switch names;
    None when fr cannot tell (no `origin/fr-config` here, nor fetched with *fetch*), which is
    never read as `repo`. Not `outside_repo`: a rebuilt worker's record outlives its marker,
    and the grant restores it."""
    import json

    from fr.placement.quiet import read_switch
    from fr.settings import SettingsError

    try:
        marker = json.loads((root / ".fr-isolation").read_text())
    except OSError, ValueError:
        marker = None
    if isinstance(marker, dict) and marker.get("placement") == "stealth":
        return "stealth"
    if _out(run, root, "rev-parse", "--verify", "--quiet", TRACKING_REF) is None:
        if not fetch:
            return None
        listed = run_network(
            run, root, ["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{CONFIG_BRANCH}"]
        )
        if listed.returncode == 2:  # origin has no fr-config: no switch, so `repo`
            return "repo"
        if listed.returncode != 0:
            return None
        # The ordinary fetch `up` makes of the switch anyway; adoption verifies the tip.
        done = run_network(
            run,
            root,
            ["git", "fetch", "--quiet", "--no-tags", "origin"]
            + [f"+refs/heads/{CONFIG_BRANCH}:{TRACKING_REF}"],
        )
        if done.returncode != 0:
            return None
    try:
        return "quiet" if read_switch(root) is not None else "repo"
    except SettingsError:
        return None


def _require_quiet(root: Path, run: Runner) -> None:
    placement = _placement(root, run)
    if placement is None:
        raise IsolationError(
            f"cannot tell this checkout's placement (no readable {TRACKING_REF}), so no signer "
            "list can be read"
        )
    if placement != "quiet":
        raise IsolationError(
            f"worker grants work under the quiet placement only, and this repo is under "
            f"{placement!r}: no signer list can be read"
        )


def unavailable(
    root: Path, env: Mapping[str, str], run: Runner = subprocess_runner, *, fetch: bool = True
) -> str | None:
    """Why no grant can adopt *root* at all (R2: a GitHub origin under quiet), or None. A
    placement fr cannot tell (even after fetching, when *fetch*) is no reason: adoption
    checks it again against the fetched tip."""
    if origin_repo(root, env, run) is None:
        return (
            "worker grants work for a GitHub repository only, and this origin is neither a "
            "github.com URL nor a Cloud session's loopback proxy"
        )
    placement = _placement(root, run, fetch=fetch)
    if placement not in (None, "quiet"):
        return (
            f"worker grants work under the quiet placement only, and this repo is under "
            f"{placement!r}"
        )
    return None


def _list_at(run: Runner, root: Path, sha: str) -> dict[str, str]:
    """The list in commit *sha*: a regular file, read without replace refs."""
    entry = _out(run, root, _NO_REPLACE, "ls-tree", sha, "--", f":(literal){FILE}")
    if entry is None:
        raise IsolationError(f"cannot read {FILE} at {CONFIG_BRANCH} {sha}")
    if not entry.strip():
        raise IsolationError(
            f"{CONFIG_BRANCH} holds no {FILE} at {sha}, so nobody may sign a worker grant; "
            "list a signer there through a reviewed change"
        )
    if not entry.startswith(("100644 blob ", "100755 blob ")):
        raise IsolationError(f"{FILE} at {CONFIG_BRANCH} {sha} is not a regular file")
    blob = entry.partition("\t")[0].split()[2]
    # Bytes, decoded strictly: a text-mode pipe would turn CR and CRLF into LF before
    # `parse` could refuse them.
    try:
        done = subprocess.run(
            ["git", _NO_REPLACE, "cat-file", "blob", blob],
            cwd=root,
            env=git_env(),
            capture_output=True,
            timeout=_TIMEOUT_S,
            check=True,
        )
        text = done.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:  # outside the shape anyway
        raise IsolationError(f"{FILE} at {sha} is not text of the shape {SHAPE}") from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise IsolationError(f"cannot read {FILE} at {CONFIG_BRANCH} {sha}") from exc
    return parse(text)


def fetched(root: Path, run: Runner = subprocess_runner) -> dict[str, str]:
    """The signers at the last fetched `fr-config`, read offline."""
    sha = (_out(run, root, "rev-parse", "--verify", "--quiet", TRACKING_REF) or "").strip()
    if not sha:
        raise IsolationError(f"{CONFIG_BRANCH} was never fetched here, so no signer is known")
    _require_quiet(root, run)
    return _list_at(run, root, sha)


def verified(root: Path, env: Mapping[str, str], run: Runner = subprocess_runner) -> dict[str, str]:
    """The signers at `fr-config`'s fresh tip, only while github.com enforces the rule on it
    and reports that very tip (R2)."""
    repo = origin_repo(root, env, run)
    if repo is None:
        raise IsolationError(
            "the origin is not a GitHub repository fr can name (a github.com URL, or a Cloud "
            "session's loopback proxy), so no signer list can be checked"
        )
    # A private ref, and no opportunistic update (`--refmap=`): nothing a check may still
    # refuse reaches the tracking ref that offline checks read.
    scratch = f"refs/fr-grant/fetch-{secrets.token_hex(6)}"
    try:
        return _verified_at(run, root, repo, scratch)
    finally:
        run(["git", "update-ref", "-d", scratch], cwd=root, timeout=_TIMEOUT_S)


def _verified_at(run: Runner, root: Path, repo: str, scratch: str) -> dict[str, str]:
    from fr.config import protection, trust

    done = run_network(
        run,
        root,
        ["git", "fetch", "--quiet", "--no-tags", "--refmap=", "origin"]
        + [f"+refs/heads/{CONFIG_BRANCH}:{scratch}"],
    )
    if done.returncode != 0:
        raise IsolationError(
            f"cannot fetch {CONFIG_BRANCH} from origin, so no signer list was read"
        )
    try:
        answer = protection.branch_protection(trust.GithubRules(), repo, CONFIG_BRANCH)
        tip = trust._branch(repo, CONFIG_BRANCH)["commit"]["sha"]
    except protection.ProtectionReadError as exc:
        raise IsolationError(
            f"cannot read the rules and tip of {CONFIG_BRANCH} on github.com/{repo}: {exc}"
        ) from exc
    if isinstance(answer, protection.NotEnforced):
        raise IsolationError(
            f"{CONFIG_BRANCH} on github.com/{repo} is not protected ({answer.reason}), so its "
            f"{FILE} proves nothing; {protection.fix_text(CONFIG_BRANCH)}"
        )
    have = (_out(run, root, "rev-parse", "--verify", "--quiet", scratch) or "").strip()
    if have != tip:
        raise IsolationError(
            f"the fetched {CONFIG_BRANCH} is {have or 'missing'}, not {tip}, the commit "
            "github.com reports: the origin serves something else"
        )
    if _out(run, root, "update-ref", TRACKING_REF, tip) is None:
        raise IsolationError(f"cannot record the verified {CONFIG_BRANCH} tip {tip}")
    _require_quiet(root, run)
    return _list_at(run, root, tip)
