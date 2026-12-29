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
proxy names the wrong repo. Only once every check has passed does `verified` record the tip
it confirmed in fr's own ref, `OWN_REF`; nothing else writes that ref, and no fetch goes into it.

The offline rule (`fetched`, for checks that make no network call; phase 2's shell guard
applies the same rule with plain git reads): a signer counts only when its identical line is
in the list at `OWN_REF` AND in the list at `TRACKING_REF` (the last fetched `fr-config`).
Both refs are looked up exactly (`git show-ref --verify --hash <full ref>`, `grant.ref_sha`),
never with `rev-parse`, which falls back to `refs/tags/<ref>`: a fetched tag never stands in.
A fetch can therefore remove a signer at once, never add one or change its key. A missing ref,
or an absent, unreadable or malformed list on either side, refuses; `fr isolation up --grant`
verifies again. Every read ignores replace refs and takes only a regular file. Grants work
under the quiet placement only.
"""

from __future__ import annotations

import base64
import binascii
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

from fr.artifacts.paths import MEMORY_REF
from fr.config.space import CONFIG_BRANCH, rel
from fr.git import git_env
from fr.isolation.branchrefs import run_network
from fr.isolation.grant import NAMESPACE, OFFLINE, ref_sha, repo_of
from fr.isolation.runner import Runner, subprocess_runner
from fr.isolation.types import IsolationError

FILE: Final = rel("worker-signers")
_NO_REPLACE: Final = "--no-replace-objects"
TRACKING_REF: Final = f"refs/remotes/origin/{CONFIG_BRANCH}"
QUIET_BRANCH: Final = MEMORY_REF.rsplit("/", 1)[-1]
OWN_REF: Final = "refs/fr/worker-signers"
"""The `fr-config` tip `verified` last confirmed with github.com; written by `verified` alone."""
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
_COMMENTED = re.compile(_LINE.pattern + r" (?P<comment>.+)")
"""A line of the right shape followed by the key's comment, as a `.pub` file ends."""
DROP_COMMENT: Final = (
    'a signer line carries no key comment: write `<name> namespaces="fr-worker-grant"` and '
    "then only the key's type and base64 fields, `cut -d' ' -f1,2 <your key>.pub`"
)
"""What to do about a key comment, stated once."""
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
        c = _COMMENTED.fullmatch(line) if m is None else None
        if c is not None and _key_holds(c["type"], c["blob"]):
            raise IsolationError(
                f"{FILE} line {number} ends with the key's comment ({c['comment']!r}); "
                f"{DROP_COMMENT}; fr reads no signer from it"
            )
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
    """`stealth` when the checkout's marker says so, else what the fetched switch names
    (`read_switch`, which also reads the old-location switch). None only when
    `origin/fr-config` is missing here and is not fetched (no *fetch*, or the fetch failed):
    never read as `repo`. A switch fr cannot read refuses with its own reason
    (`IsolationError`). Not `outside_repo`: a rebuilt worker's record outlives its marker, and
    the grant restores it."""
    import json

    from fr.placement.quiet import read_switch
    from fr.settings import SettingsError

    try:
        marker = json.loads((root / ".fr-isolation").read_text())
    except OSError, ValueError:
        marker = None
    if isinstance(marker, dict) and marker.get("placement") == "stealth":
        return "stealth"
    if ref_sha(run, root, TRACKING_REF) is None:
        if not fetch:
            return _switch_or_none(root)
        listed = run_network(
            run, root, ["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{CONFIG_BRANCH}"]
        )
        if listed.returncode not in (0, 2):  # 2: origin has no fr-config; read_switch answers
            return _switch_or_none(root)
        if listed.returncode == 2:
            # The old-location switch lives on `fr`: fetch it too, if origin has it.
            run_network(
                run,
                root,
                ["git", "fetch", "--quiet", "--no-tags", "origin"]
                + [f"+refs/heads/{QUIET_BRANCH}:{MEMORY_REF}"],
            )
        if listed.returncode == 0:
            # The ordinary fetch `up` makes of the switch anyway: it can add no signer.
            done = run_network(
                run,
                root,
                ["git", "fetch", "--quiet", "--no-tags", "origin"]
                + [f"+refs/heads/{CONFIG_BRANCH}:{TRACKING_REF}"],
            )
            if done.returncode != 0:
                return _switch_or_none(root)
    try:
        return "quiet" if read_switch(root) is not None else "repo"
    except SettingsError as exc:
        raise IsolationError(f"cannot read this repo's placement: {exc}") from exc


def _switch_or_none(root: Path) -> str | None:
    """With `origin/fr-config` missing: `quiet` when a local switch (the old location) says
    so, None (cannot tell) otherwise; a switch fr cannot read is the reason given."""
    from fr.placement.quiet import read_switch
    from fr.settings import SettingsError

    try:
        return "quiet" if read_switch(root) is not None else None
    except SettingsError as exc:
        raise IsolationError(f"cannot read this repo's placement: {exc}") from exc


def _require_quiet(root: Path, run: Runner) -> None:
    placement = _placement(root, run)
    if placement is None:
        raise IsolationError(
            f"cannot tell this checkout's placement ({TRACKING_REF} is missing), so no signer "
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
    try:
        placement = _placement(root, run, fetch=fetch)
    except IsolationError as exc:
        return str(exc)
    if placement not in (None, "quiet"):
        return (
            f"worker grants work under the quiet placement only, and this repo is under "
            f"{placement!r}"
        )
    return None


def _list_at(run: Runner, root: Path, sha: str) -> dict[str, str]:
    """The list in commit *sha*: a regular file, read without replace refs."""
    entry = _out(run, root, *OFFLINE, _NO_REPLACE, "ls-tree", sha, "--", f":(literal){FILE}")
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
            ["git", *OFFLINE, _NO_REPLACE, "cat-file", "blob", blob],
            cwd=root,
            env=git_env({"GIT_NO_LAZY_FETCH": "1"}),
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


_AGAIN = "`fr isolation up --branch <branch> --grant <grant>` verifies the list again"


def fetched(root: Path, run: Runner = subprocess_runner) -> dict[str, str]:
    """The signers that count offline: each line in both the list fr verified (`OWN_REF`)
    and the last fetched one (`TRACKING_REF`)."""
    tracked = ref_sha(run, root, TRACKING_REF)
    if tracked is None:
        raise IsolationError(f"{CONFIG_BRANCH} was never fetched here, so no signer is known")
    _require_quiet(root, run)
    own = ref_sha(run, root, OWN_REF)
    if own is None:
        raise IsolationError(f"no signer list was verified in this clone; {_AGAIN}")
    try:
        confirmed, current = _list_at(run, root, own), _list_at(run, root, tracked)
    except IsolationError as exc:
        raise IsolationError(f"{exc}; {_AGAIN}") from exc
    return {name: line for name, line in confirmed.items() if current.get(name) == line}


def verified(root: Path, env: Mapping[str, str], run: Runner = subprocess_runner) -> dict[str, str]:
    """The signers at `fr-config`'s fresh tip, only while github.com enforces the rule on it
    and reports that very tip (R2)."""
    repo = origin_repo(root, env, run)
    if repo is None:
        raise IsolationError(
            "the origin is not a GitHub repository fr can name (a github.com URL, or a Cloud "
            "session's loopback proxy), so no signer list can be checked"
        )
    from fr.config import protection, trust

    # An ordinary fetch: the offline rule lets it remove a signer, never add one.
    done = run_network(
        run,
        root,
        ["git", "fetch", "--quiet", "--no-tags", "origin"]
        + [f"+refs/heads/{CONFIG_BRANCH}:{TRACKING_REF}"],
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
    have = ref_sha(run, root, TRACKING_REF)
    if have != tip:
        raise IsolationError(
            f"the fetched {CONFIG_BRANCH} is {have or 'missing'}, not {tip}, the commit "
            "github.com reports: the origin serves something else"
        )
    _require_quiet(root, run)
    found = _list_at(run, root, tip)
    if _out(run, root, "update-ref", OWN_REF, tip) is None:  # the last step: all checks held
        raise IsolationError(f"cannot record the verified {CONFIG_BRANCH} tip {tip}")
    return found
