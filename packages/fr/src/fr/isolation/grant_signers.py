"""Who may sign a worker grant: `.fr/worker-signers` on the protected `fr-config` tip.

Spec 2026-12-batch-cloud-worker-adoption R2, R17, "Who may sign". One line per signer,
in OpenSSH's allowed-signers format, limited to the grant namespace:

    operator namespaces="fr-worker-grant" ssh-ed25519 AAAA...

A line of any other shape, a wildcard name or a name used twice refuses the whole file.
Adding a signer (the S4 Router, say) is one reviewed line on `fr-config`.

`verified` is what adopting a checkout reads: the repo from the origin (a github.com URL,
or in a Cloud session a loopback proxy URL ending in `owner/name`), its own fetch of
`fr-config`, the branch's rules and tip read from github.com alone (`trust.GithubRules`,
never a service declaration or an owner snapshot), and the fetched commit must be that tip.
`fr.config.protection.fetch_tip` is not used: it keys on the whole URL path, which behind a
proxy names the wrong repo. `fetched` is the offline read of the last fetched tip, for
checks that make no network call. Grants work under the quiet placement only.
"""

from __future__ import annotations

import base64
import binascii
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

from fr.config.space import CONFIG_BRANCH, rel
from fr.isolation.branchrefs import run_network
from fr.isolation.grant import NAMESPACE, repo_of
from fr.isolation.runner import Runner, subprocess_runner
from fr.isolation.types import IsolationError

FILE: Final = rel("worker-signers")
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
    """name -> its whole line; blank lines and `#` comments are skipped."""
    found: dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _LINE.fullmatch(line)
        if m is None or not _key_holds(m["type"], m["blob"]):
            raise IsolationError(
                f'{FILE} line {number} is not `<name> namespaces="{NAMESPACE}" <key type> '
                "<key>`; fr reads no signer from it"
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


def _placement(root: Path) -> str:
    """`stealth` when the checkout's marker says so, else what the fetched switch names. Not
    `outside_repo`: a rebuilt worker's record outlives its marker, and the grant restores it."""
    import json

    from fr.placement.quiet import read_switch
    from fr.settings import SettingsError

    try:
        marker = json.loads((root / ".fr-isolation").read_text())
    except OSError, ValueError:
        marker = None
    if isinstance(marker, dict) and marker.get("placement") == "stealth":
        return "stealth"
    try:
        return "quiet" if read_switch(root) is not None else "repo"
    except SettingsError as exc:
        raise IsolationError(f"cannot tell this checkout's placement: {exc}") from exc


def _require_quiet(root: Path) -> None:
    placement = _placement(root)
    if placement != "quiet":
        raise IsolationError(
            f"worker grants work under the quiet placement only, and this repo is under "
            f"{placement!r}: no signer list can be read"
        )


def _list_at(run: Runner, root: Path, rev: str) -> dict[str, str]:
    text = _out(run, root, "show", f"{rev}:{FILE}")
    if text is None:
        raise IsolationError(
            f"{CONFIG_BRANCH} holds no {FILE} at {rev}, so nobody may sign a worker grant; "
            "list a signer there through a reviewed change"
        )
    return parse(text)


def fetched(root: Path, run: Runner = subprocess_runner) -> dict[str, str]:
    """The signers at the last fetched `fr-config`, read offline."""
    _require_quiet(root)
    return _list_at(run, root, TRACKING_REF)


def verified(root: Path, env: Mapping[str, str], run: Runner = subprocess_runner) -> dict[str, str]:
    """The signers at `fr-config`'s fresh tip, only while github.com enforces the rule on it
    and reports that very tip (R2)."""
    from fr.config import protection, trust

    repo = origin_repo(root, env, run)
    if repo is None:
        raise IsolationError(
            "the origin is not a GitHub repository fr can name (a github.com URL, or a Cloud "
            "session's loopback proxy), so no signer list can be checked"
        )
    done = run_network(
        run,
        root,
        [
            "git",
            "fetch",
            "--quiet",
            "--no-tags",
            "origin",
            f"+refs/heads/{CONFIG_BRANCH}:{TRACKING_REF}",
        ],
    )
    if done.returncode != 0:
        raise IsolationError(
            f"cannot fetch {CONFIG_BRANCH} from origin, so no signer list was read"
        )
    _require_quiet(root)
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
    have = (_out(run, root, "rev-parse", "--verify", "--quiet", TRACKING_REF) or "").strip()
    if have != tip:
        raise IsolationError(
            f"the fetched {CONFIG_BRANCH} is {have or 'missing'}, not {tip}, the commit "
            "github.com reports: the origin serves something else"
        )
    return _list_at(run, root, tip)
