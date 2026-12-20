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
    from pathlib import Path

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


_sources: dict[str, _Source] = {}
# Only the latest write of this collect can be reloaded with the live view.
_reload: tuple[Facts, Facts] | None = None


def forget() -> None:
    global _reload
    _reload = None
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


def shared_view(facts: Facts) -> Facts:
    """What may survive this pass, whether carried in memory or read from disk."""
    # An index has its own author proof, separate from native children and issue text.
    if any(index._owner_only for index in facts.epics.values()):
        facts = facts.model_copy(
            update={
                "epics": {key: index for key, index in facts.epics.items() if not index._owner_only}
            }
        )
    owners = {repo for repo, config in facts.config.items() if config._owner_repo}
    if not owners:
        return facts

    from fr.triage.collect import _withhold_untrusted
    from fr.triage.model import TriageConfig

    configs = facts.config.copy()
    restricted: set[str] = set()
    for repo in owners:
        config = configs[repo]
        if config.pr_authors:
            restricted.add(repo)
        safe = config.model_dump(exclude=set(GUARDED_TRIAGE_KEYS))
        if facts.release_refusal(repo):
            # A stop is not permission. Standalone commands must still report it.
            safe["queue"] = {"release": "workflow"}
        configs[repo] = TriageConfig.model_validate(safe)
    saved = facts.model_copy(update={"config": configs})
    if restricted:
        # Stored claim and admission markers have no author association. They cannot
        # prove independent authority once this pass ends. Never infer a settlement.
        names = {repo.partition("/")[2].lower() for repo in restricted}
        saved = saved.model_copy(
            update={
                "issues": [
                    issue.model_copy(
                        update={"claims": [], "admit_read": False, "admit_digest": None}
                    )
                    if issue.repo in restricted
                    else issue
                    for issue in facts.issues
                ],
                "stale_in_progress": [
                    item
                    for item in facts.stale_in_progress
                    if item.key.partition("#")[0].lower() not in names
                ],
            }
        )
        saved = _withhold_untrusted(saved)
    return saved


def for_disk(facts: Facts) -> dict[str, Any]:
    """Only the collecting process can recover a live view after a write."""
    global _reload
    saved = shared_view(facts)
    if saved is facts:
        return saved.model_dump(mode="json", by_alias=True)
    # Keep only the negative release signal, not even defaults for other guarded keys.
    omissions = {
        repo: set(GUARDED_TRIAGE_KEYS) - ({"queue"} if saved.config[repo].queue else set())
        for repo, config in facts.config.items()
        if config._owner_repo
    }
    _reload = (saved, facts) if omissions else None
    return saved.model_dump(mode="json", by_alias=True, exclude={"config": omissions})


def restore_collected(facts: Facts) -> Facts:
    """Only restore the actual collecting pass, never replay a previous author decision."""
    if _reload is None or _pass(_reload[0]) != _pass(facts):
        return facts
    saved, live = _reload
    if facts != saved:
        raise TriageError(_RECOLLECT)
    for config in live.config.values():
        if config._owner_repo:
            check_fresh(config)
    return live


def queue_guard(repo: str) -> TriageConfig | None:
    """Keep the original binding even if a later grant replaces or clears the cache."""
    source = _sources.get(repo.lower())
    return source.config if source is not None else None


def recheck_queue(config: TriageConfig, root: Path) -> None:
    from fr.config.space import config_space

    try:
        space = config_space(root)
        source = _sources.get(config._owner_repo or "")
        if source is None or source.config is not config or not source.selected:
            raise TriageError(_RECOLLECT)
        grant = trust.snapshot(space)
        if grant != source.grant:
            raise TriageError(_RECOLLECT)
        require_current(space, grant)
    except SettingsError as exc:
        raise TriageError(f"{_RECOLLECT}: {exc}") from exc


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
