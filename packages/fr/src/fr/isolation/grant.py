"""The worker grant: a short signed statement that one Cloud session may use one checkout.

Spec 2026-12-batch-cloud-worker-adoption R1, R3, R7. A grant is authority, not
confinement: it names the session, the repo, the checkout, the assigned revision and the
branch, and an operator signs its text with an SSH key in the namespace `fr-worker-grant`.

- `Request` is what the worker prints (`fr isolation grant request`), `Grant` the request
  plus its life, `SignedGrant` the text exactly as signed, its signer's name and the armored
  signature. The signed text is one JSON object, sorted keys, no spaces, no final newline;
  a check verifies the text as received and never one it built again.
- `problem` is the one Python answer to R7, in two parts: `authority` (the signature, the
  life, the session, the repo, the checkout, a primary checkout) and `drift` (the branch,
  and HEAD descending from the revision). The shell guard needs only the first.

`ssh-keygen` is the only verifier: it runs with an argument list, a timeout and private
temporary files, and fr never reads a private key (`sign_text` hands its path over).
This module imports no typer, console or command module.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import posixpath
import re
import secrets
import shlex
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlsplit

from fr.isolation.runner import Runner, subprocess_runner

NAMESPACE: Final = "fr-worker-grant"
WORD_PREFIX: Final = "fr-worker-grant:"
REQUEST_PREFIX: Final = "fr-worker-request:"
ROLE: Final = "worker"
VERSION: Final = 1
DEFAULT_HOURS: Final = 24
MAX_HOURS: Final = 72
SKEW_SECONDS: Final = 300
"""A grant issued up to five minutes ahead of this clock still counts (clock skew)."""
SESSION_ENV: Final = "CLAUDE_CODE_REMOTE_SESSION_ID"
_SESSION_PREFIXES: Final = ("cse_", "session_")
_TIMEOUT_S: Final = 30
_SIGN_TIMEOUT_S: Final = 300
"""Signing may wait for the operator's passphrase at the terminal."""
_MAX_WORD: Final = 16384
"""A pasted word longer than this is no grant (a real one is about 2 KiB)."""
_NO_REPLACE: Final = "--no-replace-objects"
"""Every read of history judges the commits git holds, never a local replacement."""
OFFLINE: Final = ("-c", "protocol.allow=never")
"""A read of an object a partial clone lacks fails here: no transport, so no lazy fetch
(also on a git older than GIT_NO_LAZY_FETCH)."""

_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
_REPO = re.compile(r"[a-z0-9][a-z0-9._-]*/[a-z0-9._-]+")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@+-]*")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
_SCP = re.compile(r"[^@/:]+@[^:/]+:(?P<path>.+)")


class GrantError(ValueError):
    """A request, grant or word that does not parse; the message names what is wrong."""


def _text_field(name: str, value: object) -> str:
    if not isinstance(value, str) or not value:
        raise GrantError(f"field {name!r} must be a non-empty string")
    if _CONTROL.search(value) or not value.isprintable():
        raise GrantError(f"field {name!r} holds a control or invisible character")
    if name == "repo" and not _REPO.fullmatch(value):
        raise GrantError(f"field 'repo' must be a lower-case owner/name, not {value!r}")
    if name == "revision" and not _SHA.fullmatch(value):
        raise GrantError(f"field 'revision' must be a full commit id, not {value!r}")
    if name == "checkout" and (
        not value.startswith("/")
        or value.startswith("//")
        or "  " in value
        or posixpath.normpath(value) != value
    ):
        # Shown at the signing prompt: no padding, and one spelling per path.
        raise GrantError(f"field 'checkout' must be a normalized absolute path, not {value!r}")
    if name == "branch" and (value.startswith("-") or " " in value or ".." in value):
        raise GrantError(f"field 'branch' is not a branch name: {value!r}")
    return value


def _int_field(name: str, value: object) -> int:
    if type(value) is not int:
        raise GrantError(f"field {name!r} must be an integer")
    return value


def _canonical(data: Mapping[str, object]) -> str:
    return json.dumps(dict(data), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _unb64(word: str, prefix: str) -> Any:
    if not word.startswith(prefix):
        raise GrantError(f"not a {prefix} word")
    body = word[len(prefix) :].strip()
    if not body:
        raise GrantError(f"the {prefix} word is empty")
    if len(body) > _MAX_WORD:
        raise GrantError(f"the {prefix} word is longer than any grant")
    try:
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        return json.loads(raw.decode())
    except (binascii.Error, ValueError, RecursionError) as exc:
        raise GrantError(f"the {prefix} word does not decode") from exc


@dataclass(frozen=True)
class Request:
    """What a grant would name: printed by the worker, signed by the operator (R4)."""

    session: str
    repo: str
    checkout: str
    revision: str
    branch: str

    def __post_init__(self) -> None:
        for f in fields(self):
            _text_field(f.name, getattr(self, f.name))

    def word(self) -> str:
        return REQUEST_PREFIX + _b64(_canonical(self.__dict__))

    @classmethod
    def from_word(cls, word: str) -> Request:
        data = _unb64(word.strip(), REQUEST_PREFIX)
        names = {f.name for f in fields(cls)}
        if not isinstance(data, dict) or set(data) != names:
            raise GrantError(f"a request names exactly: {', '.join(sorted(names))}")
        return cls(**data)

    def readable(self) -> str:
        return "\n".join(f"  {f.name}: {getattr(self, f.name)}" for f in fields(self))


@dataclass(frozen=True)
class Grant:
    """A request with its version, role, id and life (epoch seconds)."""

    session: str
    repo: str
    checkout: str
    revision: str
    branch: str
    id: str
    issued: int
    expires: int
    v: int = VERSION
    role: str = ROLE

    @property
    def request(self) -> Request:
        return Request(self.session, self.repo, self.checkout, self.revision, self.branch)

    @property
    def text(self) -> str:
        return _canonical(self.__dict__)

    @classmethod
    def issue(cls, request: Request, *, hours: int, now: int, id: str | None = None) -> Grant:
        if type(hours) is not int or not 0 < hours <= MAX_HOURS:
            raise GrantError(f"a grant lasts from 1 to {MAX_HOURS} hours, not {hours!r}")
        return cls(
            **request.__dict__,
            id=id or secrets.token_hex(8),
            issued=now,
            expires=now + hours * 3600,
        )

    @classmethod
    def parse(cls, text: str) -> Grant:
        """The grant *text* states, refused unless it is exactly the canonical form of a
        closed set of well-typed fields (one text per grant)."""
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise GrantError("the grant text is not JSON") from exc
        if not isinstance(data, dict):
            raise GrantError("the grant text is not a JSON object")
        names = {f.name for f in fields(cls)}
        missing = sorted(names - set(data))
        unknown = sorted(set(data) - names)
        if missing:
            raise GrantError(f"the grant has no field {', '.join(map(repr, missing))}")
        if unknown:
            raise GrantError(f"the grant has an unknown field {', '.join(map(repr, unknown))}")
        for name in ("session", "repo", "checkout", "revision", "branch", "id", "role"):
            _text_field(name, data[name])
        for name in ("issued", "expires", "v"):
            _int_field(name, data[name])
        if data["v"] != VERSION:
            raise GrantError(f"field 'v' is {data['v']}, and fr reads version {VERSION}")
        if data["role"] != ROLE:
            raise GrantError(f"field 'role' is {data['role']!r}, not {ROLE!r}")
        if text != _canonical(data):
            raise GrantError("the grant text is not in canonical form (sorted keys, no spaces)")
        return cls(**data)


@dataclass(frozen=True)
class SignedGrant:
    """The signed text as received, its signer's name and the armored signature."""

    text: str
    signer: str
    signature: str

    def marker(self) -> dict[str, str]:
        """The three plain JSON strings the marker holds (the shell guard decodes nothing)."""
        return {"text": self.text, "signer": self.signer, "signature": self.signature}

    @classmethod
    def from_marker(cls, data: object) -> SignedGrant:
        names = {"text", "signer", "signature"}
        if not isinstance(data, dict) or set(data) != names:
            raise GrantError("a signed grant holds exactly text, signer and signature")
        if not all(isinstance(data[n], str) and data[n] for n in names):
            raise GrantError("a signed grant's text, signer and signature are strings")
        return cls(text=data["text"], signer=data["signer"], signature=data["signature"])


def encode(signed: SignedGrant) -> str:
    """The one word an operator pastes into the worker."""
    return WORD_PREFIX + _b64(_canonical(signed.marker()))


def decode(word: str) -> SignedGrant:
    return SignedGrant.from_marker(_unb64(word.strip(), WORD_PREFIX))


# ---------- the checkout ----------


def session_of(env: Mapping[str, str]) -> str | None:
    """This Cloud session's id, without its `cse_`/`session_` prefix; read only when
    `CLAUDE_CODE_REMOTE=true`."""
    if env.get("CLAUDE_CODE_REMOTE") != "true":
        return None
    raw = env.get(SESSION_ENV) or ""
    return _bare_session(raw) or None


def _bare_session(session: str) -> str:
    for prefix in _SESSION_PREFIXES:
        if session.startswith(prefix):
            return session[len(prefix) :]
    return session


def same_session(a: str, b: str) -> bool:
    """Claude writes one session id with either prefix."""
    return bool(a) and _bare_session(a) == _bare_session(b)


def repo_of(url: str) -> str | None:
    """`owner/name` of a remote URL, lower case: the last two segments of its path, without
    `.git` (a Cloud origin may go through a local proxy). None for a local path."""
    url = url.strip()
    if "://" in url:
        try:
            path = urlsplit(url).path
        except ValueError:
            return None
        if url.startswith("file:"):
            return None
    else:
        m = _SCP.fullmatch(url)
        if m is None:
            return None
        path = m["path"]
    parts = path.strip("/").removesuffix(".git").split("/")
    return "/".join(parts[-2:]).lower() if len(parts) >= 2 and all(parts[-2:]) else None


@dataclass(frozen=True)
class Facts:
    """What git and the environment say about a checkout; `descends(rev)` is whether HEAD
    descends from *rev* (None: fr cannot tell, e.g. the commit is not in the clone)."""

    session: str | None
    repo: str | None
    checkout: Path
    linked: bool
    branch: str | None
    head: str | None
    descends: Callable[[str], bool | None] = field(compare=False)


def _out(run: Runner, root: Path, *args: str) -> str | None:
    done = run(["git", *args], cwd=root, timeout=_TIMEOUT_S)
    return (done.stdout or "").strip() if done.returncode == 0 else None


def ref_sha(run: Runner, root: Path, ref: str) -> str | None:
    """The commit id the full ref *ref* names, looked up exactly (`show-ref --verify`): never
    a fallback to `refs/tags/<ref>`, `refs/heads/<ref>` or `refs/remotes/<ref>`, so a fetched
    tag cannot stand in for a ref fr trusts. None when it does not exist."""
    sha = _out(run, root, "show-ref", "--verify", "--hash", ref)
    return sha if sha and _SHA.fullmatch(sha) else None


def branch_of(run: Runner, root: Path) -> str | None:
    """The branch checked out at *root*, None when detached. The full ref, not `--short`,
    which names `heads/<b>` when a tag shares the branch's name."""
    ref = _out(run, root, "symbolic-ref", "--quiet", "HEAD")
    return ref.removeprefix("refs/heads/") if ref and ref.startswith("refs/heads/") else None


def facts(root: Path, env: Mapping[str, str], run: Runner = subprocess_runner) -> Facts:
    from fr.isolation.grant_signers import origin_repo

    root = Path(root)
    top = _out(run, root, "rev-parse", "--show-toplevel")
    checkout = Path(top).resolve() if top else root.resolve()
    dirs = (_out(run, checkout, "rev-parse", "--git-dir", "--git-common-dir") or "").split("\n")
    linked = len(dirs) != 2 or (checkout / dirs[0]).resolve() != (checkout / dirs[1]).resolve()
    # HEAD resolves through $GIT_DIR/HEAD first; every later read takes its commit id.
    head = _out(run, checkout, *OFFLINE, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    head = head if head and _SHA.fullmatch(head) else None

    def descends(revision: str) -> bool | None:
        if not _SHA.fullmatch(revision) or head is None:
            return None
        if (
            _out(run, checkout, *OFFLINE, _NO_REPLACE, "cat-file", "-e", f"{revision}^{{commit}}")
            is None
        ):
            return None
        done = run(
            ["git", *OFFLINE, _NO_REPLACE, "merge-base", "--is-ancestor", revision, head],
            cwd=checkout,
            timeout=_TIMEOUT_S,
        )
        return {0: True, 1: False}.get(done.returncode)

    return Facts(
        session=session_of(env),
        repo=origin_repo(checkout, env, run),  # the one rule `up` checks the signers with
        checkout=checkout,
        linked=linked,
        branch=branch_of(run, checkout),
        head=head,
        descends=descends,
    )


def request_for(f: Facts) -> Request:
    """What a grant for the checkout *f* describes would name (R4); a checkout no grant can
    name refuses (`GrantError`, the reason named)."""
    if f.session is None:
        raise GrantError(
            "this is not a Claude Code Cloud session with a session id "
            f"(CLAUDE_CODE_REMOTE=true and {SESSION_ENV}), and a grant names one"
        )
    if f.linked:
        raise GrantError(f"{f.checkout} is a linked worktree; a grant adopts a primary checkout")
    if f.branch is None:
        raise GrantError("HEAD is detached; a grant names the branch the checkout is on")
    if f.repo is None:
        raise GrantError("the origin's repo cannot be read, and a grant names one")
    if f.head is None:
        raise GrantError("HEAD names no commit, and a grant names one")
    return Request(f.session, f.repo, str(f.checkout), f.head, f.branch)


SIGN_PLACEHOLDERS: Final = {
    "--key": "<your private key>",
    "--session": "<the session you started>",
    "--branch": "<the branch you launched>",
    "--signer": "<your name in .fr/worker-signers>",
}
"""What the printed `grant sign` command leaves to the operator (`sign` refuses them as given):
the session and branch come from the operator's own launch, never from the worker's text, or
`sign` would compare the request with itself (R5). Quoted, so a paste runs no redirection."""


def request_text(req: Request) -> str:
    """The request as one word to paste plus a readable form, and what the operator runs."""
    ph = {k: shlex.quote(v) for k, v in SIGN_PLACEHOLDERS.items()}
    return (
        f"{req.word()}\n{req.readable()}\n"
        "The operator signs it on their own machine, from a clone of the repo. Operator: fill in "
        "the session you started and the branch you launched from YOUR launch, not from this "
        "text (and add --signer with your name in .fr/worker-signers when it is not operator):\n"
        f"  fr isolation grant sign --request {req.word()} --key {ph['--key']} "
        f"--session {ph['--session']} --branch {ph['--branch']}\n"
        "and pastes the line it prints back: "
        f"fr isolation up --branch {shlex.quote(req.branch)} --grant '<that line>'"
    )


# ---------- ssh-keygen ----------


def _ssh_keygen() -> str | None:
    return shutil.which("ssh-keygen")


_NO_KEYGEN = "ssh-keygen is not installed here, so no grant can be checked (install openssh-client)"


def sign_text(text: str, key: Path, signer: str) -> SignedGrant:
    """*text* signed with the key at *key* in the grant namespace. fr passes the path to
    ssh-keygen and never reads the key."""
    keygen = _ssh_keygen()
    if keygen is None:
        raise GrantError(_NO_KEYGEN)
    if not _NAME.fullmatch(signer):
        raise GrantError(f"signer {signer!r} is not a signer name")
    try:
        done = subprocess.run(
            [keygen, "-Y", "sign", "-f", str(key), "-n", NAMESPACE],
            input=text,
            capture_output=True,
            text=True,
            timeout=_SIGN_TIMEOUT_S,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GrantError(f"ssh-keygen could not sign: {exc}") from exc
    if done.returncode != 0 or "BEGIN SSH SIGNATURE" not in done.stdout:
        raise GrantError(f"ssh-keygen could not sign: {done.stderr.strip()}")
    return SignedGrant(text=text, signer=signer, signature=done.stdout)


def _namespace(signature: str) -> str | None:
    """The namespace an armored SSH signature was made in (the SSHSIG blob holds it in
    clear: magic, version, public key, namespace)."""
    body = "".join(
        line.strip() for line in signature.strip().splitlines() if not line.startswith("-----")
    )
    try:
        blob = base64.b64decode(body, validate=True)
    except binascii.Error, ValueError:
        return None
    if not blob.startswith(b"SSHSIG"):
        return None
    at = 6 + 4  # magic, uint32 version
    try:
        for _ in range(2):  # the public key, then the namespace
            size = int.from_bytes(blob[at : at + 4], "big")
            value = blob[at + 4 : at + 4 + size]
            if len(value) != size:
                return None
            at += 4 + size
        return value.decode()
    except UnicodeDecodeError:
        return None


def verify(signed: SignedGrant, signers: Mapping[str, str]) -> str | None:
    """None when *signed* is signed by its listed signer in the grant namespace, else why."""
    line = signers.get(signed.signer)
    if line is None:
        return f"the signer {signed.signer!r} is not listed in .fr/worker-signers"
    found = _namespace(signed.signature)
    if found is None:
        return "the grant's signature is not an SSH signature"
    if found != NAMESPACE:
        return f"the grant was signed for the namespace {found!r}, not {NAMESPACE!r}"
    keygen = _ssh_keygen()
    if keygen is None:
        return _NO_KEYGEN
    with tempfile.TemporaryDirectory(prefix="fr-grant-") as tmp:  # mode 0700
        allowed = Path(tmp) / "allowed_signers"
        sig = Path(tmp) / "grant.sig"
        for path, body in ((allowed, line + "\n"), (sig, signed.signature)):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as fh:
                fh.write(body)
        try:
            done = subprocess.run(
                [keygen, "-Y", "verify", "-f", str(allowed), "-I", signed.signer]
                + ["-n", NAMESPACE, "-s", str(sig)],
                input=signed.text,
                capture_output=True,
                text=True,
                timeout=_TIMEOUT_S,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return f"ssh-keygen could not check the grant's signature: {exc}"
    # Success and ssh-keygen's own word for it, for this signer and namespace (the shell
    # guard reads the same line).
    good = f'Good "{NAMESPACE}" signature for {signed.signer} with '
    if done.returncode != 0 or not (done.stdout or "").startswith(good):
        return (
            f"the grant's signature does not verify for signer {signed.signer!r} (the text "
            "was changed, or it was signed with another key)"
        )
    return None


# ---------- R7 ----------


def authority(
    signed: SignedGrant, facts: Facts, signers: Mapping[str, str], now: int
) -> str | None:
    """Why *signed* gives no authority over the checkout *facts* describe, or None."""
    try:
        g = Grant.parse(signed.text)
    except GrantError as exc:
        return f"the grant is malformed: {exc}"
    why = verify(signed, signers)
    if why is not None:
        return why
    if g.expires <= g.issued or g.expires - g.issued > MAX_HOURS * 3600:
        return f"the grant's life is not between 1 second and {MAX_HOURS} hours"
    if g.issued > now + SKEW_SECONDS:
        return "the grant was issued in the future (more than 5 minutes ahead of this clock)"
    if now >= g.expires:
        return "the grant has expired; ask the operator for a new one"
    if facts.session is None:
        return "this is not a Claude Code Cloud session with a session id, and a grant names one"
    if not same_session(g.session, facts.session):
        return f"the grant is for session {g.session!r}, not this session {facts.session!r}"
    if facts.repo is None:
        return "the origin's repo cannot be read, and a grant names one"
    if g.repo != facts.repo:
        return f"the grant is for repo {g.repo!r}, not the origin's {facts.repo!r}"
    if Path(g.checkout) != facts.checkout:
        return f"the grant is for the checkout {g.checkout}, not {facts.checkout}"
    if facts.linked:
        return f"{facts.checkout} is a linked worktree; a grant adopts only a primary checkout"
    return None


def drift(g: Grant, facts: Facts) -> str | None:
    """Why the checkout has left the grant's branch or revision, or None. A detached HEAD
    is not branch drift (a rebase in progress), as for a worktree workspace."""
    if facts.branch is not None and facts.branch != g.branch:
        return (
            f"branch drift: the grant is for {g.branch!r} but HEAD is {facts.branch!r} "
            f"(`git switch {shlex.quote(g.branch)}` to return)"
        )
    descends = facts.descends(g.revision)
    if descends is None:
        return f"fr cannot tell whether HEAD descends from the assigned revision {g.revision}"
    if not descends:
        return f"HEAD does not descend from the assigned revision {g.revision}"
    return None


def problem(signed: SignedGrant, facts: Facts, signers: Mapping[str, str], now: int) -> str | None:
    """R7: why the grant does not hold for this checkout (authority first, then drift)."""
    why = authority(signed, facts, signers, now)
    if why is not None:
        return why
    return drift(Grant.parse(signed.text), facts)
