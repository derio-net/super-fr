"""The `gate-pass` artifact kind: a feature's gate passes, beside its other after-merge records
(spec 2026-12-03-metadata-off-product-branch R7, §B).

`after-merge/gate-passes.yaml` in the feature's directory under quiet and stealth: `schema_version:
1`, then `passes:`, one entry per `fr gate pass` of the feature's merged PR, appended, never
rewritten:

```yaml
schema_version: 1
passes:
  - {gate: tester, walks: owed, tracker: derio-net/example#7, at: 2026-12-08T10:00:00Z, pr: 5}
```

It is evidence only: the forge label stays the gate ledger, and nothing grants a pass from
this file (R29f). The model is closed-world, the structure validator `validate_gate_passes`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final, Literal

import yaml
from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr, ValidationError, field_validator

FILE_NAME: Final = "gate-passes.yaml"


class GatePassEntry(BaseModel):
    """One recorded pass."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    gate: StrictStr
    walks: Literal["ran", "owed"]
    tracker: StrictStr | None = None
    at: StrictStr
    pr: StrictInt

    @field_validator("gate")
    @classmethod
    def _an_instance(cls, v: str) -> str:
        from fr.gates import is_instance, read_old_gate

        v = read_old_gate(v)  # R29b: a record written under the old name
        if not is_instance(v):
            raise ValueError(f"{v!r} is not a post-merge gate instance")
        return v

    @field_validator("tracker")
    @classmethod
    def _an_issue(cls, v: str | None) -> str | None:
        from fr.acceptance.model import check_issue_refs

        if v is not None:
            check_issue_refs((v,))
        return v


class OrderSkip(BaseModel):
    """One recorded skip of the landing order (gates-and-queue R29d): this feature's *gate*
    instance went ahead of PR *before*'s open post-merge ops, for *why*. It closes no op and
    passes no gate of PR *before*. Schema 2."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    kind: Literal["order-skip"] = "order-skip"
    gate: StrictStr
    before: StrictInt
    why: StrictStr
    at: StrictStr

    @field_validator("gate")
    @classmethod
    def _an_ops_post_instance(cls, v: str) -> str:
        from fr.gates import POST_MERGE_OPS_GATE, gate_of, is_instance, read_old_gate

        v = read_old_gate(v)
        if not is_instance(v) or gate_of(v) != POST_MERGE_OPS_GATE:
            raise ValueError(f"{v!r} is not an ops-post instance")
        return v

    @field_validator("why")
    @classmethod
    def _a_reason(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("an order skip names its reason")
        return v


CURRENT_VERSION: Final = 2
"""What fr writes: 2 adds `skips:` (R29d); a file at 1 holds none."""


class GatePassFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    schema_version: StrictInt = 1
    passes: tuple[GatePassEntry, ...] = ()
    skips: tuple[OrderSkip, ...] = ()


def parse(text: str) -> GatePassFile:
    """The file's model; `ValueError` naming what is wrong."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ValueError(f"not YAML: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("not a mapping with `schema_version` and `passes`")
    try:
        found = GatePassFile.model_validate(data)
    except ValidationError as e:
        raise ValueError(str(e)) from e
    for entry in found.passes:
        if (entry.walks == "owed") != (entry.tracker is not None):
            raise ValueError(f"{entry.gate}: an owed pass names its tracker, a ran one none")
    if found.skips and found.schema_version < 2:
        raise ValueError("`skips:` needs schema_version 2; an fr at 1 never wrote one")
    return found


def validate_gate_passes(path: Path) -> list[str]:
    """The structure validator of the `gate-pass` kind: one message per problem."""
    try:
        parse(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"{path}: {e}"]
    return []


def appended(text: str | None, entry: GatePassEntry | OrderSkip) -> str:
    """*text* (the file, or None when absent) with *entry* appended; the result parses. It is
    stamped 2 only once it holds a skip (p3-r6): a file of passes alone stays readable by an
    fr at 1."""
    found = parse(text) if text else GatePassFile()
    passes = [*found.passes, *((entry,) if isinstance(entry, GatePassEntry) else ())]
    skips = [*found.skips, *((entry,) if isinstance(entry, OrderSkip) else ())]
    body: dict[str, object] = {
        "schema_version": CURRENT_VERSION if skips else found.schema_version,
        "passes": [e.model_dump(exclude_none=True) for e in passes],
    }
    if skips:
        body["skips"] = [e.model_dump() for e in skips]
    out = yaml.safe_dump(body, sort_keys=False)
    parse(out)
    return out


__all__ = ["CURRENT_VERSION", "FILE_NAME", "GatePassEntry", "GatePassFile", "OrderSkip",
           "appended", "parse", "validate_gate_passes"]  # fmt: skip
