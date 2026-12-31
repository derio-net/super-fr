"""CPUs held in a test's own scratch ledger, as another command of the host would hold them."""

from __future__ import annotations

from fr.capacity.host_compute import Grant, HostCompute, ask_for, host_compute


def held(cpus: int) -> tuple[HostCompute, Grant]:
    """The ledger and the grant of *cpus* CPUs; `end` it to free them."""
    cap = host_compute()
    ask = ask_for(
        ["other"], {}, "/work", command="other", tool=None, asked=cpus, lowerable=False, workers=1
    )
    grant = cap.claim(ask, 0, lambda _why: None).grant
    assert grant is not None
    return cap, grant
