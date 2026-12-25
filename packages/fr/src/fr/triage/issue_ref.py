"""One parser for an issue reference (spec 2026-12-batch-triage-board-fixes R6).

`fr triage admit` and `fr triage issue show` read `owner/repo#n`, an issue's https URL,
and (issue show) `n` with `--repo`. A repo segment is ASCII letters, digits, `.`, `_` and
`-`, and never `.` or `..`, so a reference cannot walk a forge's API routes; a host is a
well-formed host name with an optional port. Any well-formed host is accepted: each forge
adapter decides whether it trusts it (`GhHostRefusedError`, `GlabHostRefusedError`).
A refusal quotes what was given unless it may hold a credential. Pure: it reads nothing and
builds no client.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from fr.debt.render import redact

DEFAULT_HOST = "github.com"
"""The host an `owner/repo#n` key is read on without `--host`: triage collects from GitHub
only (`fr triage collect`'s adapter), and `fr triage batch` falls back to it the same way."""

_SEGMENT = r"(?!\.{1,2}(?:/|#|$))[A-Za-z0-9_.-]+"
_PAIR = rf"{_SEGMENT}/{_SEGMENT}"
_NUMBER = r"[1-9][0-9]{0,17}"  # bounded: `int` raises on thousands of digits
_KEY_RE = re.compile(rf"(?P<repo>{_PAIR})#(?P<number>{_NUMBER})")
_URL_RE = re.compile(
    rf"https://(?P<host>[^/]+)/(?P<repo>{_PAIR})(?P<infix>/-)?/issues/(?P<number>{_NUMBER})/?"
)
_REPO_RE = re.compile(rf"{_SEGMENT}(?:/{_SEGMENT})+")
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_HOST_RE = re.compile(rf"{_LABEL}(?:\.{_LABEL})*(?::[0-9]{{1,5}})?")


class IssueRefError(ValueError):
    """A reference that names no issue; its text says why, and is safe to print."""


@dataclass(frozen=True)
class IssueRef:
    """An issue on a forge: its *host* (with any port), *repo* (`owner/repo`), *number*,
    and whether its URL had GitLab's `/-/` (*gitlab*), the one path shape that names
    its backend."""

    host: str
    repo: str
    number: int
    gitlab: bool = False

    @property
    def key(self) -> str:
        return f"{self.repo}#{self.number}"


def _quoted(text: str) -> str:
    """Refused *text* as a refusal names it: quoted, unless it may hold a credential (a URL's
    login, query or fragment, or what `redact` masks), which no refusal repeats."""
    if re.search("[@?=]", text) or redact(text) != text:
        return "what you gave (not shown: it may hold a credential)"
    return repr(text)


def check_host(host: str) -> str:
    """*host* when it is a well-formed host name with an optional port, else a refusal."""
    if not _HOST_RE.fullmatch(host):
        raise IssueRefError(f"{_quoted(host)} is not a forge host name")
    return host


def check_repo(repo: str) -> str:
    """*repo* when it is an `owner/repo` path of safe segments, else a refusal."""
    if not _REPO_RE.fullmatch(repo):
        raise IssueRefError(f"{_quoted(repo)} is not an owner/repo path")
    return repo


def parse_issue_ref(text: str, *, repo: str | None = None, host: str | None = None) -> IssueRef:
    """The issue *text* names: `owner/repo#n`, its https URL, or `n` with *repo*. A *repo*
    or *host* given beside a reference that names its own must agree with it; a key with no
    *host* is on `DEFAULT_HOST`. Raises `IssueRefError` on anything else."""
    text = text.strip()
    given_host = check_host(host.strip().lower()) if host is not None else None
    if repo is not None:
        check_repo(repo)
    url = _URL_RE.fullmatch(text)
    if url is not None:
        found = check_host(url["host"])
        if given_host is not None and given_host != found.lower():
            raise IssueRefError(f"--host {given_host} disagrees with the host of {text}")
        ref = IssueRef(found, url["repo"], int(url["number"]), gitlab=bool(url["infix"]))
    elif (key := _KEY_RE.fullmatch(text)) is not None:
        ref = IssueRef(given_host or DEFAULT_HOST, key["repo"], int(key["number"]))
    elif re.fullmatch(_NUMBER, text):
        if repo is None:
            raise IssueRefError(
                f"{text}: a bare number names no repo; give owner/repo#n or the issue's https URL"
            )
        return IssueRef(given_host or DEFAULT_HOST, repo, int(text))
    else:
        raise IssueRefError(
            f"{_quoted(text)} is not an issue: give owner/repo#n or the issue's https URL"
        )
    if repo is not None and repo.lower() != ref.repo.lower():
        raise IssueRefError(f"--repo {repo} disagrees with the reference's repo {ref.repo}")
    return ref
