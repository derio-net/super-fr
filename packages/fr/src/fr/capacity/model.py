"""The host ledger's shape: who holds a slot, who waits, and what the host said."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict

LEDGER_VERSION: Literal[1] = 1


class CapacityError(Exception):
    """The ledger, its lock or the slot setting cannot be used: nothing is granted."""


class NoSlot(CapacityError):  # noqa: N818 - reads as the state it names
    """The session holds no slot under the reservation named."""


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


Utc = Annotated[AwareDatetime, AfterValidator(_utc)]
"""A timezone-aware timestamp, held in UTC."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SessionRef(_Frozen):
    """One session: the runner that starts it and its work item id."""

    runner: str
    item: str


class Request(_Frozen):
    """A caller asking for a slot. `place` is the terminal server it asks from, if any."""

    session: SessionRef
    container: bool
    owner: str
    place: str | None


class Holder(_Frozen):
    """A reserved slot. `token` names this reservation, so an answer about an older one
    never frees it; `launched_at` is when the caller said its launch attempt was over."""

    session: SessionRef
    container: bool
    owner: str
    place: str | None
    token: str
    reserved_at: Utc
    launched_at: Utc | None = None
    silent_since: Utc | None = None
    silent_reason: str | None = None


class Waiter(_Frozen):
    """A caller that was told to wait. `since` is its first ask, `renewed_at` its last."""

    session: SessionRef
    container: bool
    owner: str
    since: Utc
    renewed_at: Utc


class Ledger(_Frozen):
    """`capacity.json`: the host's holders and waiters."""

    version: Literal[1] = LEDGER_VERSION
    holders: tuple[Holder, ...] = ()
    waiters: tuple[Waiter, ...] = ()


@dataclass(frozen=True)
class Slots:
    """How many sessions the host takes, and where that number comes from."""

    count: int
    source: str


@dataclass(frozen=True)
class Unread:
    """A sample that could not be read: it limits nothing, and this says why."""

    reason: str


@dataclass(frozen=True)
class Container:
    """The container runtime's own CPUs and memory in bytes."""

    cpus: int
    memory: int


@dataclass(frozen=True)
class Sample:
    """What the host says now: the 5-minute load per CPU, the fraction of memory
    available, and the container runtime's size."""

    load: float | Unread
    memory: float | Unread
    container: Container | Unread


AdmissionState = Literal["reserved", "held", "wait"]
WaitCause = Literal["slots", "container", "busy"]


@dataclass(frozen=True)
class Admission:
    """The answer to a request. `holder` is the slot for `reserved` and `held`; `cause`
    says what a `wait` waits for; `notes` name every sample that could not be read, and every
    slot in the caller's way whose runner cannot answer."""

    state: AdmissionState
    reason: str
    notes: tuple[str, ...] = ()
    holder: Holder | None = None
    cause: WaitCause | None = None
