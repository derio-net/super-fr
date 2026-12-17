"""The driver adapter (spec 2026-10-07-cloud-triage R10, R20, §E).

The wave driver's pass (`fr.triage.wave_driver.WaveDriver.run_pass`, policy single-sourced, R13)
runs in two environments, and the adapter is what differs between them:

- the RUNNER a batch is dispatched through. The driver decides it, not the repo: the host
  adapter keeps today's choice (`--to`, else the batch's `launch.runner`, else the repo's
  `defaults.launch.runner`), the cloud adapter dispatches every batch through
  `claude-cloud`, whatever `.fr/triage.yaml` names, and reports a batch whose explicit
  `launch.runner` is another (`refusal`), which the pass then does not dispatch;
- the clone: the host's is the operator's and is never switched off its branch; the
  cloud's is the session's own, checked out on the default branch when it is not (gh#1100);
- `post_merge`, an operation of the environment (R20): the host runs the repo's argument
  list in its clone, as today; the cloud runs nothing (every new session installs the
  current release, and the driver updates itself), so `post_merge_restart` never follows.

The loop around the pass is the host adapter's (`fr triage batch drive`); the cloud one
is a pass per wake (`fr triage drive pass`). Both construct the same `WaveDriver` and call
the same `one_pass`, given one of these.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from fr.triage.errors import TriageError
from fr.triage.lease import DriverKind
from fr.triage.model import Batch

CLOUD_RUNNER = "claude-cloud"


ADOPT_LIST_RUNNER = "herdr"
"""The runner `adopt --list` reads on a classic herdr host when `--to` names none; a driver
with a runner of its own (`Driver.adopt_runner`) reads that one instead (cloud-triage §F)."""


def adopt_list_runner() -> str:
    """`herdr-core` on an hc host, else `herdr` (spec 2026-12-herdr-core-runner R12). The
    same rule as `fr_herdr.host.host_from_env`, spelled here because `fr` never imports
    `fr_herdr`: `HERDR_ENV=1` is classic, even with `HC_TERMINAL_ID` set."""
    if os.environ.get("HERDR_ENV") != "1" and os.environ.get("HC_TERMINAL_ID"):
        return "herdr-core"
    return ADOPT_LIST_RUNNER


class _Commands(Protocol):
    def run_command(self, argv: list[str]) -> str: ...


@runtime_checkable
class Driver(Protocol):
    """What the pass asks of the environment it runs in."""

    @property
    def name(self) -> str: ...

    @property
    def kind(self) -> DriverKind: ...

    def runner_for(self, batch: Batch, to: str | None = None) -> str | None:
        """The runner *batch* is dispatched through, given the operator's `--to`; None
        leaves it to the batch's `launch.runner`, else the repo's default. Raises
        `TriageError` when this driver cannot dispatch the batch (`refusal`)."""
        ...

    def refusal(self, batch: Batch) -> str | None:
        """Why this driver does not dispatch *batch*; None when it does."""
        ...

    def post_merge(self, checkout: _Commands, argv: Sequence[str]) -> bool:
        """Run the repo's `post_merge` *argv* where this driver runs; whether it ran."""
        ...

    def carries(self, runner: str) -> bool:
        """Whether this environment has runner *runner* to load at all. A runner it does
        not carry is never loaded, not even to ask it a question (p4-o2): its batches are
        another driver's."""
        ...

    @property
    def adopt_runner(self) -> str | None:
        """The runner `adopt --list` reads when `--to` names none; None for the host's
        own default (`ADOPT_LIST_RUNNER`)."""
        ...

    @property
    def owns_checkout(self) -> bool:
        """Whether the clone the pass fast-forwards is this driver's own, so it may check
        out the default branch there (gh#1100). The host's is the operator's: never."""
        ...


@dataclass(frozen=True)
class HostDriver:
    """`fr triage batch drive`: today's loop, on the operator's host (R10)."""

    name: str = "host"
    kind: DriverKind = "host"

    def runner_for(self, batch: Batch, to: str | None = None) -> str | None:
        return to

    def refusal(self, batch: Batch) -> str | None:
        return None

    def post_merge(self, checkout: _Commands, argv: Sequence[str]) -> bool:
        checkout.run_command(list(argv))
        return True

    def carries(self, runner: str) -> bool:
        return True  # whatever the host installed; a missing one fails to load, as today

    @property
    def adopt_runner(self) -> str | None:
        return None

    @property
    def owns_checkout(self) -> bool:
        return False  # the operator's clone: a branch they left checked out is theirs


@dataclass(frozen=True)
class CloudDriver:
    """`fr triage drive pass`: one pass per wake of a long-lived cloud session (R10-R12)."""

    name: str = CLOUD_RUNNER
    kind: DriverKind = "cloud"
    runner: str = CLOUD_RUNNER

    def refusal(self, batch: Batch) -> str | None:
        named = batch.launch.runner
        if named and named != self.runner:
            return (
                f"its launch.runner is {named}, and this scope's driver dispatches through "
                f"{self.runner} only: set it (`fr triage batch edit {batch.id} --runner "
                f"{self.runner}`) or drive this batch from a host"
            )
        return None

    def runner_for(self, batch: Batch, to: str | None = None) -> str | None:
        if to and to != self.runner:
            raise TriageError(f"the cloud driver dispatches through {self.runner}, not {to}")
        why = self.refusal(batch)
        if why is not None:
            raise TriageError(f"batch {batch.id!r} is not dispatched: {why}")
        return self.runner

    def post_merge(self, checkout: _Commands, argv: Sequence[str]) -> bool:
        return False  # R20: nothing to install; each session starts on the current release

    def carries(self, runner: str) -> bool:
        return runner == self.runner

    @property
    def adopt_runner(self) -> str | None:
        return self.runner

    @property
    def owns_checkout(self) -> bool:
        return True  # the cloud session's own clone, detached at whatever it started on


HOST = HostDriver()
CLOUD = CloudDriver()


def driver_of_holder(holder: str | None) -> Driver:
    """The driver a scope's lease *holder* names (`<scope id> <kind>:<host id>`, §D):
    CLOUD for a cloud driver's identity, else HOST, unleased included. A scope a cloud
    driver drives is a cloud scope (p5-r7)."""
    identity = holder.rsplit(" ", 1)[-1] if holder else ""
    return CLOUD if identity.startswith(f"{CLOUD.kind}:") else HOST


@runtime_checkable
class Mailbox(Protocol):
    """A runner whose session actions the driver's AGENT executes (spec §F): the pass
    opens it on the scope's state directory, with the session statuses the agent wrote,
    and writes its pending requests to the outbox; `drive record` hands it the agent's
    results. `claude-cloud` implements it; fr never imports that package."""

    def open_mailbox(self, state_dir: Any, statuses: Any, *, read_only: bool = False) -> None:
        """Load the scope's mailbox from *state_dir*; with *read_only*, never write it."""
        ...

    def outbox(self) -> list[dict[str, Any]]: ...

    def record_results(self, results: list[dict[str, Any]]) -> list[str]: ...
