"""Drop a repo's own definition of a shipped lens (spec 2026-12-docs-placement-accuracy R11).

Pure: `.fr/lenses.yaml`'s text in, the new text out. Every other key, and the order of the
keys and of the remaining lens definitions, is kept; the file is re-rendered as YAML, so its
comments are not. `fr lenses reset` (`fr.commands.lenses_cmd`) decides where the text comes
from and where the result goes.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

import yaml

from fr.lenses.model import LENS_CONFIG, LensError, _load, parse_config


class _Dumper(yaml.SafeDumper):
    """Block style throughout, a multi-line string as a literal block (a lens brief)."""


def _str(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _str)


def reset_config(
    text: str | None, lens_id: str, shipped: Collection[str], *, source: str = LENS_CONFIG
) -> str:
    """*text* (None: no file) without the definition of shipped lens *lens_id*. An emptied
    `lenses:` key goes; nothing left is an empty mapping. Raises `LensError` when fr does
    not ship *lens_id*, when *text* does not define it, or when *text* is not a valid config.
    """
    if lens_id not in shipped:
        raise LensError(
            f"fr does not ship a lens {lens_id!r} (shipped: {', '.join(sorted(shipped))}): "
            "reset only drops a repo's replacement of a shipped lens; edit "
            f"{source} to remove a lens of the repo's own"
        )
    config = parse_config(text or "", source=source)
    if lens_id not in config.lenses:
        raise LensError(f"{source} does not define {lens_id!r}: the shipped text already applies")
    raw: dict[str, Any] = _load(text or "", source)
    lenses = {k: v for k, v in raw["lenses"].items() if k != lens_id}
    out = {k: v for k, v in raw.items() if k != "lenses" or lenses}
    if lenses:
        out["lenses"] = lenses
    if not out:
        return "{}\n"
    return yaml.dump(
        out, Dumper=_Dumper, sort_keys=False, default_flow_style=False, allow_unicode=True
    )
