"""One count of agent sessions per host (spec 2026-12-batch-host-capacity).

A caller reserves a slot in the host's ledger before it starts a session; the slot stays
taken until the session's runner says it is absent, and the longest waiter goes first.
The package imports no runner, no `fr.triage` and no console: runners come in as callables.
"""
