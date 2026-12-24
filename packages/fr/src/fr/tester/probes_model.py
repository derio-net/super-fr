"""A plan's probes, `probes.yaml` (spec 2026-11-29-tester-gate-walker R18).

A probe has an `id`, an optional `timeout`, an optional `since: true`, and either a `run`
command, or a `snapshot` and `compare` pair, or all three. Closed-world: an unknown key
is refused by name. A Test Plan step names its probes with `(probe: <id>[, <id>…])`
(`fr.spec.Step.probes`). A probe never decides an outcome (R20); this module only holds
the commands.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

PROBES_FILE = "probes.yaml"
PROBE_ID_PATTERN = r"^[A-Za-z0-9][\w.-]*$"


class Probe(BaseModel):
    """One probe: what it runs, and when (R18, R19)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: StrictStr = Field(pattern=PROBE_ID_PATTERN)
    run: StrictStr | None = Field(default=None, min_length=1)
    snapshot: StrictStr | None = Field(default=None, min_length=1)
    compare: StrictStr | None = Field(default=None, min_length=1)
    since: StrictBool = False
    timeout: StrictInt | StrictFloat | None = Field(default=None, gt=0)

    @field_validator("run", "snapshot", "compare")
    @classmethod
    def _printable(cls, value: str | None) -> str | None:
        """A command the operator is shown before granting it must read as it runs: a
        control character (an escape that erases the line, a carriage return) or a
        bidirectional override could make the shown text differ from what runs. Tab and
        newline stay (a multi-line script)."""
        from fr.ops.mask import CONTROL_PATTERN

        if value is not None and (bad := re.search(CONTROL_PATTERN, value)) is not None:
            raise ValueError(
                f"holds the control character U+{ord(bad.group()):04X}; a probe command is "
                "shown to the operator before it is trusted, so it must print as it runs"
            )
        return value

    @model_validator(mode="after")
    def _paired(self) -> Probe:
        if (self.snapshot is None) != (self.compare is None):
            raise ValueError(
                f"probe `{self.id}`: `snapshot` and `compare` come as a pair (one without "
                "the other has nothing to compare)"
            )
        if self.run is None and self.snapshot is None:
            raise ValueError(
                f"probe `{self.id}`: needs a `run` command, or a `snapshot` and `compare` pair"
            )
        return self


class ProbesFile(BaseModel):
    """A plan's `probes.yaml`: its probes, each id once."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: int = 1
    probes: tuple[Probe, ...] = ()

    @model_validator(mode="after")
    def _unique(self) -> ProbesFile:
        seen: set[str] = set()
        for probe in self.probes:
            if probe.id in seen:
                raise ValueError(f"probe `{probe.id}` is defined twice")
            seen.add(probe.id)
        return self

    def ids(self) -> frozenset[str]:
        return frozenset(p.id for p in self.probes)


def load_probes(plan_dir: Path) -> ProbesFile | None:
    """The plan's `probes.yaml`, or `None` when it has none. Raises `ValueError` (a
    pydantic `ValidationError`, a YAML error, a duplicate key or an unreadable file)
    for a file that does not read."""
    import yaml

    from fr.yamlio import StrictLoader

    path = plan_dir / PROBES_FILE
    if path.is_symlink():
        raise ValueError(f"{path} is a link: a plan's probes are read from the plan itself")
    if not path.is_file():
        return None
    try:
        data = yaml.load(path.read_text(), Loader=StrictLoader) or {}  # noqa: S506
    except (yaml.YAMLError, OSError, UnicodeDecodeError) as e:
        raise ValueError(f"{path}: {e}") from e
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected `schema_version` and `probes:`")
    return ProbesFile.model_validate(data)
