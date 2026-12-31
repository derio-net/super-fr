"""The two declarations and what a runner says about itself (spec 2026-12-batch-station-bindings
R1, R4, R5, R10). Pure: text in, values out.

- `.fr/stations.yaml` (`StationsFile`): per station, the capabilities it `requires`, the
  isolation `profile` it runs in and the most sessions of it at once (`limit`).
- `hosts.yaml` (`HostFile`): per station, the ordered bindings that staff it on this host
  (the first, then its fallbacks), the profiles the host can enter, how it isolates a new
  workspace, its `slots` and the spaces it serves.

Both are closed-world: an unknown or repeated key, an unknown capability, a malformed name and
a wrong type are a `StationsError` naming the file and the field. A model name passes
`fr.bindings.valid_model_name`, so it can never become an option on a probe's command line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Annotated, Any, Final, Literal, NoReturn

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictInt, ValidationError

from fr.capabilities import CAPABILITIES
from fr.stations.reach import shown
from fr.workflow.model import Station as StationName
from fr.yamlio import StrictLoader

SCHEMA_VERSION: Final = 1
"""The one version of both files this fr reads."""


class StationsError(ValueError):
    """A stations or host file fr cannot use; the message names the file and the field."""


def _capability(value: str) -> str:
    if value not in CAPABILITIES:
        raise ValueError(f"unknown capability {value!r} (one of {', '.join(sorted(CAPABILITIES))})")
    return value


def _harness(value: str) -> str:
    from fr.harness.model import HARNESSES

    if value not in HARNESSES:
        raise ValueError(f"unknown harness {value!r} (one of {', '.join(HARNESSES)})")
    return value


def _model(value: str) -> str:
    from fr.bindings import valid_model_name

    if not valid_model_name(value):
        raise ValueError(
            f"{value!r} is not a model name: `<provider>/<model>` or a bare name, no part "
            "starting with `-` or holding whitespace or `=`"
        )
    return value


def _matching(pattern: str, what: str) -> AfterValidator:
    compiled = re.compile(pattern)

    def check(value: str) -> str:
        if compiled.fullmatch(value) is None:
            raise ValueError(f"{value!r} is not {what}")
        return value

    return AfterValidator(check)


_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_.-]+)+")
"""`<owner>/<repo>`; a GitLab owner may be `<group>/<subgroup>`."""


def _space(value: str) -> str:
    from fr.artifacts.paths import unsafe_branch

    slug, at, branch = value.partition("@")
    dots = any(part in (".", "..") for part in slug.split("/"))
    if _SLUG.fullmatch(slug) is None or dots or (at and unsafe_branch(branch) is not None):
        raise ValueError(
            f"{value!r} is not a space: `<owner>/<repo>`, or `<owner>/<repo>@<branch>` for a "
            "stealth tracking branch"
        )
    return value


def same_space(one: str, other: str) -> bool:
    """Whether two spaces are one: a forge ignores the case of `<owner>/<repo>`, git does
    not ignore a branch's."""
    slug, _, branch = one.partition("@")
    other_slug, _, other_branch = other.partition("@")
    return slug.casefold() == other_slug.casefold() and branch == other_branch


Capability = Annotated[str, AfterValidator(_capability)]
Profile = Annotated[
    str, _matching(r"[A-Za-z0-9][A-Za-z0-9._-]*", "a profile name (a `.devcontainer/<profile>/`)")
]
Space = Annotated[str, AfterValidator(_space)]
Runner = Annotated[str, _matching(r"[a-z][a-z0-9-]*", "a runner name (`fr.runners` entry point)")]
Positive = Annotated[StrictInt, Field(ge=1)]


class _Closed(BaseModel):
    """Closed-world and frozen: an unknown key is an error, never ignored."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Station(_Closed):
    """One station: what its sessions need."""

    requires: tuple[Capability, ...] = ()
    profile: Profile | None = None
    limit: Positive | None = None


class StationsFile(_Closed):
    """`.fr/stations.yaml`: the repo's stations, each replacing a shipped one of its name."""

    schema_version: StrictInt
    stations: dict[StationName, Station] = {}


class Binding(_Closed):
    """Who staffs a station: a runner starting a harness with a model."""

    runner: Runner
    harness: Annotated[str, AfterValidator(_harness)]
    model: Annotated[str, AfterValidator(_model)]
    provides: tuple[Capability, ...] | None = None
    """What this binding provides; None: what its runner declares (R5)."""
    spaces: Annotated[tuple[Space, ...], Field(min_length=1)] | None = None
    """Only these of the host's spaces; None: every space it serves."""


class HostFile(_Closed):
    """`hosts.yaml`: this host's bindings, the first of each list used, the rest fallbacks."""

    schema_version: StrictInt
    bindings: dict[StationName, Annotated[list[Binding], Field(min_length=1)]] = {}
    profiles: tuple[Profile, ...] = ()
    isolation: Literal["devcontainer", "worktree"] | None = None
    """How a new workspace on this host isolates when `FR_ISOLATION_TARGET` is unset
    (`fr.isolation.mode`, gh#2069); None: the host does not say."""
    slots: Positive | None = None
    spaces: tuple[Space, ...] = ()

    def unlisted(self) -> list[str]:
        """Every binding space the host's `spaces:` does not list, as `<field>: <space>`."""
        return [
            f"`bindings.{station}#{place}.spaces`: {space!r} is not in the host's `spaces:`"
            for station, chain in self.bindings.items()
            for place, binding in enumerate(chain, 1)
            for space in binding.spaces or ()
            if not any(same_space(space, listed) for listed in self.spaces)
        ]


@dataclass(frozen=True)
class RunnerFacts:
    """What a registered runner class says about itself, read without building it (R10).
    `fr_dispatch.registry.runner_facts` answers it; `fr` never imports that package here."""

    name: str
    messenger: bool
    """Whether the class satisfies `fr_dispatch.protocols.SessionMessenger`."""
    capabilities: frozenset[str]
    harnesses: frozenset[str] | None
    """The fr harness ids it can start; None: it does not say."""


class _Loader(StrictLoader):
    """`StrictLoader` whose every refusal knows its line."""

    def duplicate_key(self, node: Any, key_node: Any, key: Any) -> NoReturn:
        raise yaml.constructor.ConstructorError(
            None, None, f"repeated key `{key}`", key_node.start_mark
        )

    def construct_object(self, node: Any, deep: bool = False) -> Any:
        try:
            return super().construct_object(node, deep=deep)  # type: ignore[no-untyped-call]
        except (ValueError, TypeError, LookupError, AttributeError) as exc:
            # PyYAML's scalar constructors leak these (a date `2026-13-45`, `!!int x`).
            raise yaml.constructor.ConstructorError(
                None, None, f"a value cannot be read ({exc})", node.start_mark
            ) from exc


def _yaml_problem(exc: yaml.YAMLError) -> str:
    """What is wrong and on which line: PyYAML's own text spreads it over several."""
    mark = getattr(exc, "problem_mark", None)
    if mark is None:
        return str(exc)
    return f"line {mark.line + 1}: {getattr(exc, 'problem', None) or 'not valid YAML'}"


def _not_text(doc: Any, where: str = "", seen: set[int] | None = None) -> str | None:
    """The first mapping key of *doc* that is not text (`on:` is `true` in YAML), or None.
    *seen* holds the containers already read: an alias shares one, so each is read once."""
    seen = set() if seen is None else seen
    if id(doc) in seen:
        return None
    if isinstance(doc, (dict, list)):
        seen.add(id(doc))
    if isinstance(doc, dict):
        for key, value in doc.items():
            if not isinstance(key, str):
                inside = f" in `{where}`" if where else ""
                return f"key `{key!r}`{inside} is not text; quote it"
            if (why := _not_text(value, f"{where}.{key}" if where else key, seen)) is not None:
                return why
    elif isinstance(doc, list):
        for place, value in enumerate(doc, 1):
            if (why := _not_text(value, f"{where}#{place}", seen)) is not None:
                return why
    return None


def _field(loc: tuple[int | str, ...]) -> str:
    out = ""
    for part in loc:
        if part == "[key]":
            continue
        out += f"#{part + 1}" if isinstance(part, int) else f".{part}" if out else str(part)
    return out


def _problems(exc: ValidationError) -> str:
    """Every error of *exc*, each as `` `<field>`: <what is wrong> ``."""
    said = []
    for err in exc.errors():
        what = {"extra_forbidden": "unknown key", "missing": "missing"}.get(
            err["type"], str(err["msg"]).removeprefix("Value error, ")
        )
        field = _field(err["loc"])
        said.append(f"`{field}`: {what}" if field else what)
    return "; ".join(said)


def parse_versioned[M: BaseModel](
    model: type[M], data: bytes | str, source: str, newest: int, error: type[Exception]
) -> M:
    """The closed-world *model* from a versioned YAML file's *data*: strict YAML, text keys,
    `schema_version: <newest>`. Anything else is an *error* naming *source* and the field."""
    try:
        text = data.decode("utf-8") if isinstance(data, bytes) else data
    except UnicodeDecodeError as exc:
        raise error(f"{source}: not UTF-8 text ({exc.reason})") from exc
    try:
        doc = yaml.load(text, Loader=_Loader)  # noqa: S506 — _Loader is a SafeLoader
        not_text = _not_text(doc)
    except yaml.YAMLError as exc:
        raise error(f"{source}: not valid YAML: {_yaml_problem(exc)}") from exc
    except RecursionError as exc:
        raise error(f"{source}: not valid YAML: nested too deeply") from exc
    if not isinstance(doc, dict):
        raise error(f"{source}: must be a mapping with `schema_version: {newest}`")
    if not_text is not None:
        raise error(f"{source}: {not_text}")
    version = doc.get("schema_version")
    if version is None:
        raise error(f"{source}: `schema_version`: missing (this fr reads {newest})")
    if isinstance(version, int) and not isinstance(version, bool) and version > newest:
        raise error(
            f"{source}: `schema_version`: {version} is newer than this fr reads "
            f"({newest}); upgrade fr"
        )
    if version != newest or isinstance(version, bool):
        raise error(f"{source}: `schema_version`: must be {newest}, got {shown(version)}")
    try:
        return model.model_validate(doc)
    except ValidationError as exc:
        raise error(f"{source}: {_problems(exc)}") from None


def parse_stations(data: bytes | str, source: str) -> StationsFile:
    """`.fr/stations.yaml` from *data*; *source* names it in every error."""
    return parse_versioned(StationsFile, data, source, SCHEMA_VERSION, StationsError)


def parse_host(data: bytes | str, source: str) -> HostFile:
    """`hosts.yaml` from *data*; *source* names it in every error. A binding's space must be
    one the host lists."""
    host = parse_versioned(HostFile, data, source, SCHEMA_VERSION, StationsError)
    if unlisted := host.unlisted():
        raise StationsError(f"{source}: {'; '.join(unlisted)}")
    return host
