"""`fr settings init`'s text, generated from the model's field descriptions (spec R3).

Every key is present, commented out at its default, under a comment block stating the
allowed values, what the default does and what the non-default trades away. The prose
is each field's own `description=`, so the file cannot drift from the schema.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel
from pydantic.fields import FieldInfo

from fr.settings.model import PLACEHOLDERS, SCHEMA_VERSION, Settings

_PLAIN = re.compile(r"^[A-Za-z0-9_-]+$")


def _scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, list):
        return "[" + ", ".join(_scalar(v) for v in value) + "]"
    if isinstance(value, int):
        return str(value)
    return str(value) if _PLAIN.match(str(value)) else json.dumps(str(value))


def _allowed(name: str, field: FieldInfo) -> str | None:
    extra = field.json_schema_extra
    if isinstance(extra, dict) and "allowed" in extra:
        return ", ".join(str(v) for v in extra["allowed"])  # type: ignore[union-attr]
    if name.endswith("_issue"):
        usable = PLACEHOLDERS if name == "with_issue" else PLACEHOLDERS - {"issue"}
        return "text using " + " ".join(f"{{{p}}}" for p in sorted(usable))
    if name == "schema_":
        return (
            "1, 2, 3, 4 (2 is needed by the triage section, 3 by workflows and "
            "forge.pr_sections, 4 by environments)"
        )
    return None


def _emit(model: type[BaseModel], instance: BaseModel, depth: int, out: list[str]) -> None:
    pad = "  " * depth
    for name, field in model.model_fields.items():
        # The schema line shows the current schema, so a file uncommented whole still parses.
        value = SCHEMA_VERSION if name == "schema_" else getattr(instance, name)
        key = field.alias or name
        out.append("##")
        allowed = _allowed(name, field)
        if allowed is not None:
            out.append(f"## {pad}Allowed: {allowed}")
        for line in (field.description or "").splitlines():
            out.append(f"## {pad}{line}")
        if isinstance(value, BaseModel):
            out.append(f"#{pad}{key}:")
            _emit(type(value), value, depth + 1, out)
        else:
            out.append(f"#{pad}{key}: {_scalar(value)}")


QUIET_LIMITATION = (
    "Known limitation: a host whose fr predates quiet support (plan 3 of spec "
    "2026-11-04-repo-feature-settings) never looks for this switch, and writes its "
    "artifacts on the feature branch as under `repo`."
)
"""R23's known limitation, stated in the file and by `fr settings init --quiet`."""

QUIET_PROTECTION = (
    "The policy keys below are read from `fr-config` (R2; S1 R5), so whoever can push it "
    "can change them: give `fr-config` the same branch protection as the default branch."
)


def render_init(
    placement: str = "repo", environments: Sequence[tuple[str, bool]] | None = None
) -> str:
    """The commented defaults file: `.fr/settings.yaml`, or (quiet) the switch, which
    says `placement: quiet` and nothing else. fr writes the same bytes to two places
    (`fr.config.space.write_settings`), so the prose names both. *environments* (name,
    holds_final), asked at a terminal (gates-and-queue R36b), are written live, with
    the schema they need."""
    if placement == "quiet":
        out = [
            "## fr settings for this repo's QUIET placement (spec "
            "2026-11-04-repo-feature-settings R2, R23).",
            "## This is .fr/settings.yaml on the orphan `fr-config` branch, read from",
            "## origin/fr-config: an edit has no effect until it is pushed there. fr keeps the",
            "## same bytes as the root settings.yaml of `fr` for older fr (S1 R6): edit both.",
            *(f"## {line}" for line in _wrap(QUIET_PROTECTION)),
            *(f"## {line}" for line in _wrap(QUIET_LIMITATION)),
            "## Every other key is commented out at its default; to change one, drop the single",
            "## leading `#` of its line (lines starting `##` are prose).",
        ]
    elif placement == "stealth":
        out = [
            "## fr settings for one target of a STEALTH tracking repo (spec "
            "2026-11-04-repo-feature-settings R2, R5, R24).",
            "## This is <target-dir>/.fr/settings.yaml on the tracking repo's <branch>-config,",
            "## read from that ref: an edit has no effect until it is pushed there. fr keeps",
            "## the same bytes as <target-dir>/settings.yaml on <branch> (S1 R6): edit both.",
            "## Stealth sets the forge keys itself (labels, comments and issues off, pr_body",
            "## minimal) and git.push and git.pr to ask (code reaches the target only after",
            "## the operator confirms): they are shown at those values, and an explicit",
            "## contrary value is refused by `fr settings check` and `fr run start`.",
            "## Every other key is commented out at its default; to change one, drop the single",
            "## leading `#` of its line (lines starting `##` are prose).",
        ]
    else:
        out = [
            "## fr settings for this repo (spec 2026-11-04-repo-feature-settings).",
            "## Read from the default branch: an edit has no effect until it lands there.",
            "## Every key is commented out at its default; to change one, drop the single leading",
            "## `#` of its line (lines starting `##` are prose).",
        ]
    _emit(Settings, Settings.model_validate({}), 0, out)
    if placement in ("quiet", "stealth"):
        out = [f"placement: {placement}" if line == "#placement: repo" else line for line in out]
    if placement == "stealth":
        out = [_stealth_forge(line) for line in out]
    if environments:
        live = [f"  - {{name: {n}, holds_final: {str(f).lower()}}}" for n, f in environments]
        out = [f"schema: {SCHEMA_VERSION}" if line == f"#schema: {SCHEMA_VERSION}" else line
               for line in out]  # fmt: skip
        at = out.index("#environments: null")
        out[at : at + 1] = ["environments:", *live]
    return "\n".join(out) + "\n"


def _stealth_forge(line: str) -> str:
    """A commented forge or git key at stealth's own value (R5; alacarte R6, R7)."""
    from fr.placement.stealth import QUIET_FORGE
    from fr.settings.load import STEALTH_GIT

    for key, value in {**QUIET_FORGE, **STEALTH_GIT}.items():
        stripped = line.lstrip("#")
        if stripped.strip().startswith(f"{key}:") and line.startswith("#"):
            indent = stripped[: len(stripped) - len(stripped.lstrip())]
            return f"#{indent}{key}: {value}"
    return line


def _wrap(text: str, width: int = 84) -> list[str]:
    import textwrap

    return textwrap.wrap(text, width)
