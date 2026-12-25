"""Read the issue at admission; collected facts are not a native relationship cache."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fr.epic.index import IndexBlockError, find_index
from fr.ghclient import (
    GhClient,
    HostRefusedError,
    UnsupportedForgeOperation,
    declares_unsupported,
    native_children,
)
from fr.hostclient import FORGE_ERRORS
from fr.issue_relations import IssueState, NativeSnapshot, QualifiedIssue, admission_verdict
from fr.triage.errors import ConfigError, ForgeError, TriageError
from fr.triage.intake import intake_reason, intake_trusted
from fr.triage.model import TriageConfig

_READ_ERRORS: tuple[type[Exception], ...] = (
    *FORGE_ERRORS,
    TriageError,
    UnsupportedForgeOperation,
    ValueError,
    OSError,
)


_FAILED_READS: tuple[type[Exception], ...] = (ForgeError, *FORGE_ERRORS)


def read_issue_record(client: GhClient, repo: str, number: int) -> dict[str, Any]:
    """Read exactly one issue, including on adapters without batch support."""
    if declares_unsupported(client, "view_issue_record"):
        # Plain forges can read one issue without supporting batch intake.
        read = getattr(client, "admission_issue", None)
        if read is None:
            raise ValueError("no single-issue read")
        record: dict[str, Any] = read(repo, number)
    else:
        record = client.view_issue_record(repo, number)
        if not isinstance(record, dict) or not isinstance(url := record.get("url"), str):
            raise ValueError("missing issue URL")
        parsed = urlsplit(url)
        if not parsed.hostname or parsed.path.lower() != f"/{repo.lower()}/issues/{number}":
            raise ValueError("unexpected issue URL")
    if (
        not isinstance(record, dict)
        or type(record.get("number")) is not int
        or record["number"] != number
        or record.get("pull_request") is not None
        or not isinstance(record.get("body"), str)
    ):
        raise ValueError("incomplete issue record")
    return record


def _author_config(client: GhClient, repo: str, root: Path | None) -> TriageConfig | None:
    """The repo's reviewed triage configuration. A failed read is a `ConfigError` that names
    the file and the cause: the issue and its index were read, so they are not to blame."""
    from fr.config.space import rel
    from fr.debt.render import redact
    from fr.triage.config_trust import reviewed_config

    try:
        return reviewed_config(client, repo, root, purpose="epic author trust")
    except HostRefusedError:
        raise
    except _FAILED_READS as exc:
        detail = " ".join(redact(str(exc)).split())
        raise ConfigError(f"cannot read {rel('triage')} for epic author trust: {detail}") from exc


def _trusted_index(
    client: GhClient,
    repo: str,
    record: dict[str, Any],
    config: TriageConfig | None,
    viewer: str | None,
    root: Path | None,
) -> bool:
    try:
        if find_index(record["body"]) is None:
            return False
    except IndexBlockError:
        return False  # reserved-looking prose alone is not a valid index
    author = record.get("author")
    login = author.get("login") if isinstance(author, dict) else None
    if not isinstance(login, str) or not login:
        raise ValueError("missing author")
    if config is None:  # run start has no collected trust settings
        viewer = client.authenticated_login()
        if not viewer:
            raise ValueError("unknown viewer")
        config = _author_config(client, repo, root)
    trusted = intake_trusted(config or TriageConfig(), viewer)
    # Trust the author, not an operator's admission of the issue's text or labels.
    if intake_reason(login, None, (), trusted) is None:
        return True
    association = record.get("authorAssociation")
    if not association and not declares_unsupported(client, "issue_association"):
        association = client.issue_association(repo, record["number"])
    if not isinstance(association, str) or not association:
        if declares_unsupported(client, "issue_associations"):
            return False
        raise ValueError("missing author association")
    return intake_reason(login, association, (), trusted) is None


def admission_refusal(
    client: GhClient,
    repo: str,
    number: int,
    *,
    config: TriageConfig | None = None,
    viewer: str | None = None,
    root: Path | None = None,
) -> str:
    """An empty string admits a leaf. Unknown supported reads never admit one."""
    try:
        children = native_children(client, repo, number)
        if children:
            snapshot = NativeSnapshot(QualifiedIssue(repo, number), IssueState.UNKNOWN, children)
            return admission_verdict(snapshot).reason
        return index_refusal(client, repo, number, config=config, viewer=viewer, root=root)
    except HostRefusedError as exc:
        return f"{repo}#{number}: {exc}"
    except _READ_ERRORS:
        return f"{repo}#{number}: cannot verify children or epic index; check access and retry"


def index_refusal(
    client: GhClient,
    repo: str,
    number: int,
    *,
    config: TriageConfig | None,
    viewer: str | None,
    root: Path | None = None,
) -> str:
    """The remaining admission check once the live child read has allowed a leaf."""
    try:
        record = read_issue_record(client, repo, number)
        state = IssueState(str(record.get("state")).lower())
        if state is IssueState.UNKNOWN:
            raise ValueError("unknown issue state")
        trusted = _trusted_index(client, repo, record, config, viewer, root)
        if repo.count("/") > 1:  # a GitLab subgroup, not a native identity
            return f"{repo}#{number}: trusted epic index; select a child instead" if trusted else ""
        snapshot = NativeSnapshot(QualifiedIssue(repo, number), state, ())
        return admission_verdict(snapshot, trusted).reason
    except (HostRefusedError, ConfigError) as exc:
        return f"{repo}#{number}: {exc}"
    except _READ_ERRORS:
        return f"{repo}#{number}: cannot verify children or epic index; check access and retry"


def run_issue_refusal(root: Path, number: int) -> str:
    from fr._hosts import origin_slug
    from fr.hostclient import client_for

    if not (repo := origin_slug(root)):
        return f"cannot check #{number}: origin does not identify a repository"
    return admission_refusal(client_for(root), repo, number, root=root)
