"""Bind guarded values to the exact GitHub snapshot that supplied this pass.

The queue asks its guard before checking freshness; post-merge asks afterwards.
Both select the config via Facts.config_for. A copied or reloaded facts file has
no provenance, and a new collect invalidates even an identical older config.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import yaml
from pydantic import ValidationError

from fr.config import trust
from fr.config.grants import Grant
from fr.config.protection import GUARDED_TRIAGE_KEYS, ProtectionError
from fr.settings import SettingsError
from fr.triage.errors import TriageError

if TYPE_CHECKING:
    from fr.config.space import ConfigSpace
    from fr.triage.model import Facts, TriageConfig

_RECOLLECT = (
    "quiet owner authorization or collected configuration changed; re-run `fr triage collect`"
)


@dataclass
class _Source:
    grant: Grant
    config: TriageConfig
    values: str
    selected: bool = False
    written: tuple[str, str, str] | None = None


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


def _pass(facts: Facts) -> tuple[str, str, str]:
    return facts.kind, facts.scope, facts.collected_at


def omit_guarded(facts: Facts, data: dict[str, Any]) -> None:
    """Never persist an owner's executable values or trusted authors in shared facts."""
    for repo, config in facts.config.items():
        if config._owner_repo is None:
            continue
        for key in GUARDED_TRIAGE_KEYS:
            data["config"][repo].pop(key, None)
        source = _sources.get(repo.lower())
        if source is not None and source.config is config:
            source.written = _pass(facts)


def restore_collected(facts: Facts) -> None:
    """The driver reloads facts after writing. Only the live collect can supply guarded keys."""
    if not _sources:
        return
    for repo, config in facts.config.items():
        source = _sources.get(repo.lower())
        if source is None or source.written != _pass(facts):
            continue
        if (
            config.model_fields_set.intersection(GUARDED_TRIAGE_KEYS)
            or config.model_dump(exclude=set(GUARDED_TRIAGE_KEYS))
            != source.config.model_dump(exclude=set(GUARDED_TRIAGE_KEYS))
            or source.values != source.config.model_dump_json(by_alias=True)
        ):
            raise TriageError(_RECOLLECT)
        facts.config[repo] = source.config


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
