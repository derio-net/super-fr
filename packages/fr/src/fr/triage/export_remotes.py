"""Which repo a git remote URL names, for the export guards (spec 2026-11-30-forge-text-redaction
R6). Pure parsing, shared by `fr triage state export` and the wave driver's export, which
must each prove the repo an export is pushed to is the one they guarded.
"""

from __future__ import annotations

from fr import _hosts
from fr.triage.privacy import EXPORT_DESTINATION, VisibilityUnreadable


def remote_slug(remote: str, url: str) -> str:
    """The `owner/repo` that *url* (of *remote*) names. Anything but a github.com repo is
    `VisibilityUnreadable`: no other host's visibility can be read, so it is never judged
    safe."""
    m = _hosts._REMOTE_HOST_RE.match(url)
    host = m.group(1) if m else None
    slug = _hosts.slug_from_url(url)
    if host is None or host.lower() != "github.com" or slug is None:
        raise VisibilityUnreadable(
            f"cannot read the visibility of the {EXPORT_DESTINATION} remote {remote} "
            f"({host or 'unknown host'}): only github.com repos can be read; refusing to "
            "export state that may hold private issues to it (cloud-triage R8)"
        )
    return slug
