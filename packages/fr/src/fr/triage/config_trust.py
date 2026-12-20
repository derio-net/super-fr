"""Bind guarded values to the exact GitHub snapshot that supplied this pass.

The queue asks its guard before checking freshness; post-merge asks afterwards.
Both select the config via Facts.config_for. A copied or reloaded facts file has
no provenance, and a new collect invalidates even an identical older config.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import yaml
from pydantic import ValidationError

from fr.config import trust
from fr.config.grants import Grant
from fr.config.protection import ProtectionError
from fr.settings import SettingsError
from fr.triage.errors import TriageError

if TYPE_CHECKING:
    from fr.config.space import ConfigSpace
    from fr.triage.model import TriageConfig

_RECOLLECT = (
    "quiet owner authorization or collected configuration changed; re-run `fr triage collect`"
)


@dataclass
class _Source:
    grant: Grant
    config: TriageConfig
    values: str
    selected: bool = False


_sources: dict[str, _Source] = {}


def forget() -> None:
    _sources.clear()


def for_read(forge: object, repo: str) -> Grant | None:
    """The reader must itself target github.com; no guess based on a matching slug."""
    from fr.config.grants import present
    from fr.real_ghclient import RealGhClient
    from fr.real_ghrestclient import RealGhRestClient
    from fr.triage.collect import ClientForge

    repo = repo.lower()
    _sources.pop(repo, None)
    if not isinstance(forge, ClientForge) or not present(repo):
        return None
    reader = forge.client
    if (
        not isinstance(reader, (RealGhClient, RealGhRestClient))
        or (reader._host or os.getenv("GH_HOST") or "github.com").lower() != "github.com"
        or getattr(reader, "relationship_host", None) not in (None, "github.com")
    ):
        return None
    return trust.verified(repo)


def bind(grant: Grant, config: TriageConfig) -> None:
    config._owner_repo = grant.repo
    _sources[grant.repo] = _Source(grant, config, config.model_dump_json(by_alias=True))
    trust.announce(grant)


def select(repo: str, config: TriageConfig) -> None:
    if _sources and (source := _sources.get(repo.lower())) is not None:
        source.selected = source.config is config


def check_fresh(config: TriageConfig) -> None:
    repo = config._owner_repo
    if repo is None:
        return
    source = _sources.get(repo)
    if source is None:
        raise TriageError(_RECOLLECT)
    source.selected = False
    try:
        if (
            source.config is not config
            or source.values != config.model_dump_json(by_alias=True)
            or trust.verified(repo) != source.grant
        ):
            raise TriageError(_RECOLLECT)
    except SettingsError as exc:
        raise TriageError(f"{_RECOLLECT}: {exc}") from exc
    source.selected = True


def require_current(space: ConfigSpace, grant: Grant | None) -> None:
    """At effect time compare the selected object with the actual authenticated git bytes."""
    from fr.triage.model import parse_triage_config

    if grant is None:
        if _sources and space.placement == "quiet":
            prior = _sources.get(trust.origin(space.product) or "")
            if prior is not None and prior.selected:
                raise ProtectionError(_RECOLLECT)
        return
    source = _sources.get(grant.repo)
    if source is None or not source.selected or source.grant != grant:
        raise ProtectionError(_RECOLLECT)
    try:
        text = trust.read(space, grant.sha, "triage")
        actual, _ = parse_triage_config(yaml.safe_load(text or "") or {})
    except (yaml.YAMLError, ValidationError) as exc:
        raise ProtectionError(_RECOLLECT) from exc
    if (
        text is None
        or actual.model_dump_json(by_alias=True) != source.values
        or source.config.model_dump_json(by_alias=True) != source.values
    ):
        raise ProtectionError(_RECOLLECT)
