"""A change fragment, pure (spec 2026-12-09-quiet-cutover R54).

Two homes, one shape: `.changes/<branch-slug>.yaml` under the `repo` placement (the file
an author writes today: `bump` and `summary`), and `features/<id>/docs/fr/changes/<id>.yaml`
below a quiet or stealth feature root (the `change-fragment` kind: the same two keys and
`schema_version`). `scripts/changes.py` holds the script-side copy of these rules, which runs
with no `fr` installed; `tests/unit/test_change_model.py` pins both to one table of cases.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

import yaml

from fr.yamlio import StrictLoader

BUMPS: Final = ("patch", "minor", "major")
KEYS: Final = ("bump", "summary")
SCHEMA_VERSION: Final = 1
"""The `change-fragment` kind's version, born at 1 (`fr.artifacts.registry`)."""


class ChangeError(ValueError):
    """An invalid fragment; the message names the source and the field. `field` alone (never
    the message, which may quote the file) is what a published surface may show."""

    def __init__(self, message: str, field: str = "fragment") -> None:
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class Fragment:
    bump: str
    summary: str


def check_fields(bump: object, summary: object, source: str = "fragment") -> Fragment:
    """A `Fragment` from raw values, or `ChangeError` naming *source* and the field."""
    if not isinstance(bump, str) or bump not in BUMPS:
        raise ChangeError(f"{source}: bump: {bump!r} is not one of {', '.join(BUMPS)}", "bump")
    if not isinstance(summary, str) or not summary.strip():
        raise ChangeError(f"{source}: summary: must be a non-empty one-line string", "summary")
    if "\n" in summary or "\r" in summary:
        raise ChangeError(f"{source}: summary: must be a single line", "summary")
    return Fragment(bump, summary.strip())


def parse(text: str, source: str = "fragment") -> Fragment:
    """The fragment in *text*: `bump` and `summary`, and an optional `schema_version: 1`;
    any other key, a duplicate key or a non-mapping is refused."""
    try:
        data = yaml.load(text, Loader=StrictLoader)  # noqa: S506
    except yaml.YAMLError as e:
        raise ChangeError(f"{source}: not valid YAML: {e}", "yaml") from None
    if not isinstance(data, dict):
        raise ChangeError(f"{source}: top level must be a mapping", "fragment")
    for key in data:
        if key not in (*KEYS, "schema_version"):
            raise ChangeError(
                f"{source}: {key}: unknown key (allowed: {', '.join(KEYS)})", "unknown key"
            )
    if "schema_version" in data and data["schema_version"] != SCHEMA_VERSION:
        raise ChangeError(
            f"{source}: schema_version: {data['schema_version']!r} is not 1", "schema_version"
        )
    for key in KEYS:
        if key not in data:
            raise ChangeError(f"{source}: {key}: missing", key)
    return check_fields(data["bump"], data["summary"], source)


def inert_summary(summary: str) -> str:
    """A quiet fragment's *summary* as ONE Markdown code span (p5-r3..r5): the fragment is not
    reviewed in a pull request, so no link, autolink (a bare URL, `www.`), mention, reference,
    math, list or HTML in it may render as markup. Control characters and line breaks become
    spaces; the fence is one backtick longer than any run inside, padded by a space."""
    text = " ".join(re.sub(r"[\x00-\x1f\x7f\x85\u2028\u2029]", " ", summary).split())
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    return f"{fence} {text or '(no summary)'} {fence}"


def dump(fragment: Fragment) -> str:
    """The stored form of *fragment*: the stamp, then `bump` and `summary`."""
    body = yaml.safe_dump(
        {"bump": fragment.bump, "summary": fragment.summary},
        sort_keys=False,
        default_flow_style=False,
        allow_unicode=True,
        width=10_000,
    )
    return f"schema_version: {SCHEMA_VERSION}\n{body}"


def aggregate(fragments: list[Fragment]) -> str | None:
    """The highest bump among *fragments*, or None when there are none."""
    if not fragments:
        return None
    return max((f.bump for f in fragments), key=BUMPS.index)


def bumped(version: str, bump: str | None) -> str:
    """The final *version* (`X.Y.Z`) moved by *bump* (None leaves it as is). A release
    candidate's arithmetic is `scripts/versions.py`'s, which the release script owns."""
    parts = version.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ChangeError(f"{version!r} is not X.Y.Z")
    major, minor, patch = (int(p) for p in parts)
    if bump is None:
        return version
    if bump not in BUMPS:
        raise ChangeError(f"unknown bump {bump!r}")
    if bump == "major":
        return f"{major + 1}.0.0"
    if bump == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"
