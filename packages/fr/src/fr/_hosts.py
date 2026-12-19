"""Backend identity — which git-forge CLI a repo talks to.

`detect_backend()` is the single place that answers "gh, glab, or tea for
this repo?" for the whole codebase (fr apply's CLI wiring, the isolation
lifecycle, and scaffold all resolve through this instead of hardcoding gh). Resolution order:

1. `.devcontainer/fr-profiles.yaml`'s `forge:` service (or, in a version-1
   file, its flat top-level `backend:` key), if present — authoritative.
   It's the only way to declare Gitea (no free SaaS-hostname default exists
   for it — self-hosting is the norm) or a self-hosted GitLab/GitHub
   Enterprise instance. Resolution itself lives in
   `fr.services.resolve.resolve_services`; this module's functions are thin
   wrappers over its `forge` (spec 2026-09-28-fr-profiles-services §3.B).
2. Else: `git remote get-url origin`'s hostname, matched against
   `DEFAULT_HOST_BACKENDS` (github.com / gitlab.com only).
3. Else: `"github"` — today's only behavior, preserved so a repo that
   configures nothing sees no change.

Two separate questions about the instance *hostname* are answered here,
and the split is load-bearing rather than cosmetic (gh-486, spec §4.D):

- `declared_host(repo_root)` — the declared forge host, and nothing inferred.
  An operator expectation, so `hostclient.client_for` may warn when fr
  cannot honour it for the resolved backend.
- `host_for(repo_root)` — what a forge CLI should actually be pointed at:
  the declared host, else the origin's hostname when it is not one of
  `DEFAULT_HOST_BACKENDS`, else None. A *derived* host is an inference,
  never an expectation, and must not be warned about: a GitHub Enterprise
  repo derives one for backend `github`, a configuration that works fine
  because `gh` resolves the same host itself.

See docs/fr/specs/2026-07-09-multi-backend-git-host-adapters-design.md
for the research behind this design (§1), and
docs/fr/specs/2026-09-19-gitlab-contents-ref-and-self-hosted-hosts-design.md
§4.C for the host-resolution fallback.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast
from urllib.parse import quote, urlparse

if TYPE_CHECKING:
    from fr.services.model import ResolvedService

HostBackend = Literal["github", "gitlab", "gitea"]

# Only the two hosts with a fixed, universally-recognized SaaS domain.
# Deliberately no "gitea.com" entry: unlike GitHub/GitLab, self-hosting is
# the norm for Gitea specifically, so even a gitea.com-hosted repo should
# name its backend explicitly rather than have it inferred — see
# test_gitea_requires_explicit_config.
DEFAULT_HOST_BACKENDS: dict[str, HostBackend] = {
    "github.com": "github",
    "gitlab.com": "gitlab",
}

# Used by fr_dispatch.prompt (dispatched-agent prompt wording) — lives here,
# not in a runner adapter, since fr_dispatch depends only on `fr`, never on
# an adapter (fr_dispatch is meant to be runner-agnostic). See docs/fr/specs/
# 2026-07-09-multi-backend-git-host-adapters-design.md §2/§7.
TAG_FOR_BACKEND: dict[HostBackend, str] = {"github": "gh", "gitlab": "gl", "gitea": "gt"}
BACKEND_FOR_TAG: dict[str, HostBackend] = {v: k for k, v in TAG_FOR_BACKEND.items()}

_REMOTE_HOST_RE = re.compile(r"^(?:[\w+.-]+://)?(?:[^@/]+@)?([^/:]+)")

# Warn-once guard for `detect_backend`'s unrecognized-origin-host fallback
# (gh-486 gap 2, spec §4.D) — module-level and keyed on the bare hostname,
# since `detect_backend` is called often (fr apply, isolation lifecycle,
# scaffold) and must not become chatty across repeated calls for the same
# repo/host.
_WARNED_UNKNOWN_HOSTS: set[str] = set()


def origin_hostname(repo_root: Path) -> str | None:
    """Best-effort hostname from `git remote get-url origin`. None on any
    failure (no repo, no remote, git not found) — callers fall through."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError, FileNotFoundError:
        return None
    if result.returncode != 0:
        return None
    url = (result.stdout or "").strip()
    if not url:
        return None
    m = _REMOTE_HOST_RE.match(url)
    return m.group(1) if m else None


_REMOTE_PATH_RE = re.compile(r"^(?:[\w+.-]+://)?(?:[^@/]+@)?[^/:]+(?::\d+)?[:/](.+?)(?:\.git)?/?$")


def redact_url(url: str) -> str:
    """*url* with any userinfo (`user:password@`, `x-access-token:<token>@`) dropped, host
    and path kept: the one spelling of a remote URL in a message fr shows or publishes
    (sec-redact-remote-url). An scp-like `git@host:path` carries no secret and is kept."""
    from urllib.parse import urlsplit, urlunsplit

    try:
        parts = urlsplit(url)
    except ValueError:
        return "<a remote URL fr cannot parse>"
    if parts.scheme and "@" in parts.netloc:
        return urlunsplit(parts._replace(netloc=parts.netloc.rpartition("@")[2]))
    return url


def is_local_url(url: str) -> bool:
    """A local path or `file:` URL: no forge repository, whatever `slug_from_url` would
    read from it (a relative fixture path such as `../owner/repo.git` still gives a slug)."""
    scheme = re.match(r"^([A-Za-z][\w+.-]*)://", url)
    if scheme:
        return scheme.group(1).lower() == "file"
    if url.startswith(("/", ".", "~", "file:")):
        return True
    colon, slash = url.find(":"), url.find("/")
    # scp-like `[user@]host:path` has its ':' before any '/'
    return colon <= 0 or (slash != -1 and slash < colon)


def slug_from_url(url: str) -> str | None:
    """The `owner/repo` path of a remote URL (https, ssh://, scp-like)."""
    m = _REMOTE_PATH_RE.match(url.strip()) if url.strip() else None
    return m.group(1) if m else None


def origin_slug(repo_root: Path) -> str | None:
    """The `owner/repo` (GitLab: `group/sub/project`) path of `origin`, from
    `git remote get-url origin` — local, no network. None on any failure, so a
    caller asking a forge about it reads "unknown" rather than guessing."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError, FileNotFoundError:
        return None
    url = (result.stdout or "").strip() if result.returncode == 0 else ""
    m = _REMOTE_PATH_RE.match(url) if url else None
    return m.group(1) if m else None


def blob_link(host: str, slug: str, backend: str, ref: str, path: str) -> str:
    """The web link to *path* (repo-relative, `/`-separated) at *ref* (a sha or a branch)
    of the repository *slug* on *host*: GitHub `<repo>/blob/<ref>/<path>`, GitLab
    `<repo>/-/blob/<ref>/<path>`, Gitea `<repo>/src/commit/<ref>/<path>`. The one place a
    blob URL is spelt (`blob_url`, `fr.render.spec_url`)."""
    base = f"https://{host}/{slug}"
    tail = quote(path, safe="/")
    if backend == "gitlab":
        return f"{base}/-/blob/{ref}/{tail}"
    if backend == "gitea":
        return f"{base}/src/commit/{ref}/{tail}"
    return f"{base}/blob/{ref}/{tail}"


def blob_url(root: Path, sha: str, path: str) -> str | None:
    """The web link to *path* (repo-relative, `/`-separated) at commit *sha* of `origin`'s
    repository (`blob_link`). None when the origin host or path cannot be read, or
    *sha* or *path* is empty, so a caller prints no link rather than a wrong one (spec
    2026-12-03-metadata-off-product-branch R17)."""
    host, slug = origin_hostname(root), origin_slug(root)
    if not (host and slug and sha and path):
        return None
    return blob_link(host, slug, detect_backend(root), sha, path)


def backend_for_hostname(hostname: str | None) -> HostBackend:
    """Resolve a backend from a bare hostname alone — the plain heuristic
    tier of `detect_backend`, for contexts that only have a URL, not a
    `repo_root` to read explicit config from (e.g. `fr.services.resolve`,
    which has only the origin's hostname). Falls
    back to "github" the same way `detect_backend` does when nothing
    else resolves.
    """
    if hostname and hostname in DEFAULT_HOST_BACKENDS:
        return DEFAULT_HOST_BACKENDS[hostname]
    return "github"


# A forge URL's PATH identifies the forge where its HOSTNAME cannot.
# `backend_for_hostname` knows two SaaS domains, so every self-hosted
# instance falls through to "github" — fine as a default for a repo that
# can declare `backend:`, useless for a bare URL, which is all a
# caller without a checkout has (gh-486 gap 2).
#
# Each pattern is ANCHORED on a route keyword followed by a complete
# numeric segment, and that anchoring is the whole correctness argument.
# A plain `"/merge_requests/" in path` test cannot tell a route from a
# NAME, so `github.com/owner/merge_requests/pull/5` — a real GitHub PR in
# a repo that happens to be called `merge_requests` — classified as
# GitLab, and `owner/pulls/pull/5` as Gitea. Both were found in review;
# both are unusual repo names, neither is absurd. Requiring `/<n>` after
# the keyword means a name only collides if it is ALSO followed by a bare
# number, and the ordering then resolves that: a real route later in the
# path still wins because the more specific forge patterns are tried
# first.
#
# Residual, accepted: a BRANCH named `merge_requests/12` inside a
# non-route URL (`/o/r/tree/merge_requests/12`) still reads as GitLab.
# These three call sites only ever receive PR/MR and Issue URLs, never a
# tree URL, so closing it would mean parsing forge route grammars — more
# machinery than the risk earns.
_URL_SHAPES: tuple[tuple[re.Pattern[str], HostBackend], ...] = (
    # /-/merge_requests/7 and pre-dash /merge_requests/7 alike
    (re.compile(r"/(?:-/)?merge_requests/\d+(?:/|$)"), "gitlab"),
    # `/-/work_items/N` is what GitLab's API returns for an Issue since its
    # work-items migration — the shape a real tracking_issue URL actually has
    # (captured live 2026-09-19). Missing it meant `fr_dispatch.prompt` still
    # said "GitHub Issue" for a self-hosted GitLab phase, which is exactly the
    # thing this table was added to fix.
    (re.compile(r"/-/(?:issues|work_items)/\d+(?:/|$)"), "gitlab"),
    (re.compile(r"/pulls/\d+(?:/|$)"), "gitea"),
    (re.compile(r"/pull/\d+(?:/|$)"), "github"),
)


def backend_for_url(url: str) -> HostBackend:
    """Resolve a backend from a forge URL: its path shape first, its
    hostname second.

    For `fr.hostclient.client_for_url`, `fr_dispatch.prompt` and the stealth
    placement, which hold a URL and no checkout, so `detect_backend`'s config tier is
    unavailable. A bare `/issues/N` is deliberately NOT a shape: it is
    both GitHub's and Gitea's, so it falls through to the hostname rather
    than being guessed — the same documented Gitea boundary as before.
    (GitLab's `/-/issues/N` IS unambiguous, thanks to the route infix.)
    See spec §4.C2 and `_URL_SHAPES` on why each pattern is anchored."""
    parsed = urlparse(url)
    for pattern, backend in _URL_SHAPES:
        if pattern.search(parsed.path):
            return backend
    return backend_for_hostname(parsed.hostname)


def _forge(repo_root: Path) -> ResolvedService:
    """The resolved `forge` service alone (no CI probe), leniently — these consumers have always
    promised never to raise. Imported late: `fr.services.resolve` imports
    this module's origin helpers."""
    from fr.services.resolve import resolve_forge

    return resolve_forge(repo_root, lenient=True)


def detect_backend(repo_root: Path) -> HostBackend:
    """Resolve which git-forge backend `repo_root` talks to: the `forge`
    service's type (spec 2026-09-28-fr-profiles-services §3.B) — declared
    `forge:`, a version-1 `backend:`, else the origin tiers in the module
    docstring. Never raises — a malformed or absent
    `.devcontainer/fr-profiles.yaml` and an unreadable git remote both fall
    through to the next tier rather than erroring."""
    forge = _forge(repo_root)
    if forge.source == "default":
        hostname = origin_hostname(repo_root)
        if (
            hostname
            and hostname not in DEFAULT_HOST_BACKENDS
            and hostname not in _WARNED_UNKNOWN_HOSTS
        ):
            _WARNED_UNKNOWN_HOSTS.add(hostname)
            print(
                f"warning: origin host {hostname!r} is not a recognized forge; "
                'assuming backend "github". Declare it as `forge: {type: gitlab}` '
                "(or gitea) in .fr/profiles.yaml, or run "
                "`fr init scaffold --backend <b>`.",
                file=sys.stderr,
            )
    return cast(HostBackend, forge.type)


def declared_host(repo_root: Path) -> str | None:
    """The forge host the operator DECLARED — `forge.host`, or a version-1
    `host:` — and nothing inferred. An operator EXPECTATION, which is why
    `hostclient.client_for` warns when fr cannot honour it for the
    resolved backend — see spec §4.D. Use `host_for` to actually target
    an instance; use this only when the *provenance* matters."""
    forge = _forge(repo_root)
    return forge.host if forge.host_source in ("declared", "legacy") else None


def self_hosted_hostname(hostname: str | None) -> str | None:
    """The hostname, but only when it is NOT a recognized SaaS domain —
    else None. `github.com`/`gitlab.com` need no override, and naming one
    would make an ordinary repo look self-hosted. Shared by `host_for`
    (which has a checkout) and `fr.hostclient.client_for_url` (which has
    only a URL), so the rule cannot drift between them — see gh-486, spec §4.C."""
    if hostname and hostname not in DEFAULT_HOST_BACKENDS:
        return hostname
    return None


def host_for(repo_root: Path) -> str | None:
    """Which instance hostname this repo's forge CLI should talk to: the
    `forge` service's host — declared, else the origin's own hostname when
    it is not a recognized SaaS domain, else None.

    The fallback is what makes `forge: {type: gitlab}` sufficient on its own
    for a self-hosted repo (gh-486 gap 1): the host is already in the remote
    the operator has. `github.com`/`gitlab.com` return None so nothing
    changes for a SaaS repo — returning a host there would make every
    normal repo look self-hosted. Never raises, same as `declared_host`."""
    return _forge(repo_root).host
