"""`feature.yaml`: what fr keeps about one feature itself (spec 2026-12-12-fr-branch-layout R4,
section A). The `feature` artifact kind, born at version 1.

It replaces `OWNER`, `BASE` and `HEADS`: the branch, the product commit the branch stood on
and the heads fr pushed, oldest first. `fork` and `spec` and `formerly` are written by a
conversion or a move only (the old ids of R9; the feature whose spec this one delivered, R6).

The file is input from whoever can push to the placement branch. So it is a closed-world model
read with the strict YAML loader (a repeated key is refused, never resolved to the last one),
and every branch, commit and path in it is judged here, before anything uses it. A refusal
names the file and the field.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

import re
from typing import Annotated, Any, Final, Literal

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, StrictStr, ValidationError

from fr.artifacts import paths
from fr.artifacts.bookkeeping import is_full_sha
from fr.artifacts.layout import FEATURE_FILE
from fr.artifacts.paths import control_character
from fr.yamlio import StrictLoader

SCHEMA: Final = 1
FILE: Final = FEATURE_FILE
_SEGMENT: Final = re.compile(r"[A-Za-z0-9._-]+")
_FORK: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
MAX_TEXT: Final = 256 * 1024
"""The longest `feature.yaml` read, in bytes: some thousands of heads. The other is longer, one
line for each old path of a repository."""
MAX_REPO_TEXT: Final = 4 * MAX_TEXT
FEATURE_ID: Final = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])-[A-Za-z0-9][A-Za-z0-9._-]*")
"""A new feature's id: `<YYYY-MM>-<name>` (R10)."""


class FeatureFileError(ValueError):
    """`feature.yaml` is not valid: each problem names the file and the field."""

    def __init__(self, where: str, problems: list[str]) -> None:
        self.where = where
        self.problems = problems
        super().__init__(f"{where}: " + "; ".join(problems))


def _branch(value: str) -> str:
    why = paths.unsafe_branch(value)
    if why is not None:
        raise ValueError(f"{value!r} cannot name a branch: {why}")
    return value


def _fork(value: str) -> str:
    if not _FORK.fullmatch(value) or not value.strip("."):
        raise ValueError(f"{value!r} is not a fork owner's name")
    return value


def _sha(value: str) -> str:
    if not is_full_sha(value):
        raise ValueError(f"{value!r} is not a full commit id")
    return value


def _old_id(value: str) -> str:
    if not _SEGMENT.fullmatch(value) or not value.strip("."):
        raise ValueError(f"{value!r} is not an id (one segment of letters, digits, `.`, `_`, `-`)")
    return value


def _feature_id(value: str) -> str:
    if not FEATURE_ID.fullmatch(value):
        raise ValueError(f"{value!r} is not a feature id (`<YYYY-MM>-<name>`)")
    return value


def _relative(value: str) -> str:
    from fr.artifacts.view import unsafe_path

    if control_character(value):
        raise ValueError(f"{value!r} holds a control character, so it is no path of fr")
    if not value or "\\" in value or value.startswith("/") or unsafe_path(value):
        raise ValueError(f"{value!r} is not a path below a directory")
    return value


Branch = Annotated[StrictStr, AfterValidator(_branch)]
Sha = Annotated[StrictStr, AfterValidator(_sha)]
OldId = Annotated[StrictStr, AfterValidator(_old_id)]
Relative = Annotated[StrictStr, AfterValidator(_relative)]


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class MergeRecordPart(_Closed):
    """What another directory of a joined feature recorded (§D): kept, never judged by."""

    base: Sha | None = None
    heads: list[Sha] = []
    branch: Branch | None = None
    merged: Sha | None = None
    """The merge its own record named. Without one, where its part stood is not known."""


class Formerly(_Closed):
    """The ids and paths this feature had before a conversion or a move (R9)."""

    features: list[OldId] = []
    spec: OldId | None = None
    plans: dict[OldId, OldId] = {}
    """Plan folder name -> its old id."""
    runs: dict[OldId, OldId] = {}
    debug: dict[OldId, OldId] = {}
    paths: dict[Relative, Relative] = {}
    """Other old paths (evidence, notes) -> where each is now, below the feature's directory."""
    acceptance_merged: Sha | None = None
    """The merge its acceptance rows stood at in their old directory (§E)."""
    merge_records: list[MergeRecordPart] = []


class FeatureFile(_Closed):
    """One `feature.yaml`."""

    fr_schema: Literal[1]
    branch: Branch | None = None
    """Absent: a spec nobody has started (R7)."""
    fork: Annotated[StrictStr, AfterValidator(_fork)] | None = None
    base: Sha | None = None
    heads: list[Sha] = []
    spec: Annotated[StrictStr, AfterValidator(_feature_id)] | None = None
    formerly: Formerly | None = None


class RepoFormerly(_Closed):
    """`repo/formerly.yaml`: the old paths of what belongs to no feature, the old directories
    that held nothing else, and the merge its legacy acceptance rows stood at (§E). Written by a
    conversion or a move only."""

    features: list[OldId] = []
    """The old ids that are no feature's now."""
    paths: dict[Relative, Relative] = {}
    """Old path -> where the file is now, below `repo/`."""
    acceptance_merged: Sha | None = None
    merge_records: list[MergeRecordPart] = []
    """What those directories recorded: kept, never judged by."""


def _loc(parts: tuple[Any, ...]) -> str:
    out = ""
    for part in parts:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out or "<root>"


def _load(text: str, limit: int) -> tuple[Any, str | None]:
    """(what *text* holds, None), or (None, why it cannot be read). The text is somebody
    else's: YAML's own constructors raise whatever they meet (a date that is none, a bad
    tag, nesting deeper than the stack), and none of it may reach a reader of the others."""
    if len(text.encode("utf-8", "surrogateescape")) > limit:
        return None, f"is longer than {limit} bytes"
    try:
        return yaml.load(text, Loader=StrictLoader), None  # noqa: S506 - a safe loader
    except yaml.YAMLError as e:
        return None, f"not valid YAML: {e}"
    except Exception as e:
        return None, f"not valid YAML: {type(e).__name__}: {str(e)[:200]}"


def claimed_by(text: str) -> tuple[str | None, str | None]:
    """The (branch, fork) that *text* names, whatever else is wrong with it: what a refusal
    goes by, never an answer."""
    data, _ = _load(text, MAX_TEXT)
    if not isinstance(data, dict):
        return None, None
    branch, fork = data.get("branch"), data.get("fork")
    return (branch if isinstance(branch, str) else None, fork if isinstance(fork, str) else None)


def problems_of(text: str) -> tuple[FeatureFile | None, list[str]]:
    """(the parsed file, or None) and what is wrong with *text*, one message per problem."""
    data, why = _load(text, MAX_TEXT)
    if why is not None:
        return None, [why]
    if data is None:
        return None, ["file is empty"]
    if not isinstance(data, dict):
        return None, [f"top level must be a mapping, got {type(data).__name__}"]
    try:
        parsed = FeatureFile.model_validate(data)
    except ValidationError as e:
        out = []
        for err in e.errors():
            field = _loc(tuple(err["loc"]))
            msg = (
                f"missing required field `{field}`"
                if err["type"] == "missing"
                else f"invalid field `{field}`: {err['msg']}"
            )
            out.append(msg)
        return None, out
    problems = []
    if len(set(parsed.heads)) != len(parsed.heads):
        problems.append("invalid field `heads`: a commit is listed twice")
    if parsed.formerly is not None and parsed.formerly.features != list(
        dict.fromkeys(parsed.formerly.features)
    ):
        problems.append("invalid field `formerly.features`: an id is listed twice")
    return (None if problems else parsed), problems


def parse_repo_formerly(text: str, where: str = "formerly.yaml") -> RepoFormerly:
    """*text* as `repo/formerly.yaml`, or `FeatureFileError` naming *where* and each field."""
    data, why = _load(text, MAX_REPO_TEXT)
    if why is not None:
        raise FeatureFileError(where, [why])
    try:
        return RepoFormerly.model_validate({} if data is None else data)
    except ValidationError as e:
        found = [f"invalid field `{_loc(tuple(err['loc']))}`: {err['msg']}" for err in e.errors()]
        raise FeatureFileError(where, found) from e


def parse_feature(text: str, where: str = FILE) -> FeatureFile:
    """*text* as a `feature.yaml`, or `FeatureFileError` naming *where* and each field."""
    parsed, problems = problems_of(text)
    if parsed is None:
        raise FeatureFileError(where, problems)
    return parsed


def render_feature(feature: FeatureFile) -> str:
    """The text of *feature*: fixed key order, what is absent left out."""
    data = feature.model_dump(exclude_none=True)
    formerly = data.get("formerly")
    if isinstance(formerly, dict):
        data["formerly"] = {k: v for k, v in formerly.items() if v not in ([], {})}
        if not data["formerly"]:
            del data["formerly"]
    if not data.get("heads"):
        data.pop("heads", None)
    return yaml.safe_dump(data, sort_keys=False, default_flow_style=False, allow_unicode=True)


def render_repo_formerly(formerly: RepoFormerly) -> str:
    """The text of `repo/formerly.yaml`, what is absent left out."""
    data = {k: v for k, v in formerly.model_dump(exclude_none=True).items() if v not in ([], {})}
    return yaml.safe_dump(data, sort_keys=False, default_flow_style=False, allow_unicode=True)


__all__ = [
    "FEATURE_ID",
    "FILE",
    "MAX_REPO_TEXT",
    "MAX_TEXT",
    "SCHEMA",
    "FeatureFile",
    "FeatureFileError",
    "Formerly",
    "MergeRecordPart",
    "RepoFormerly",
    "claimed_by",
    "parse_feature",
    "parse_repo_formerly",
    "problems_of",
    "render_feature",
    "render_repo_formerly",
]
