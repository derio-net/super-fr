"""A plan's probes, `probes.yaml` (spec 2026-11-29-tester-gate-walker R18).

A probe has an `id`, an optional `timeout`, an optional `since: true`, and either a `run`
command, or a `snapshot` and `compare` pair, or all three. Closed-world: an unknown key
is refused by name. A Test Plan step names its probes with `(probe: <id>[, <id>…])`
(`fr.spec.Step.probes`). A probe never decides an outcome (R20); this module only holds
the commands.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, StrictStr, model_validator

PROBES_FILE = "probes.yaml"
PROBE_ID_PATTERN = r"^[A-Za-z0-9][\w.-]*$"


class Probe(BaseModel):
    """One probe: what it runs, and when (R18, R19)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: StrictStr = Field(pattern=PROBE_ID_PATTERN)
    run: StrictStr | None = Field(default=None, min_length=1)
    snapshot: StrictStr | None = Field(default=None, min_length=1)
    compare: StrictStr | None = Field(default=None, min_length=1)
    since: bool = False
    timeout: float | None = Field(default=None, gt=0)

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
    pydantic `ValidationError` or a YAML error) for a file that does not read."""
    import yaml

    path = plan_dir / PROBES_FILE
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text()) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected `schema_version` and `probes:`")
    return ProbesFile.model_validate(data)
