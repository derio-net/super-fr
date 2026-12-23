"""The form of a profile's `reach:` (spec 2026-12-batch-station-bindings R8). Pure.

`reach:` lists the network endpoints work in a profile needs, each `<host>:<port>`: a DNS
name, an IPv4 address or a bracketed IPv6 address, and a port from 1 to 65535. No scheme, path
or wildcard: each entry names something one bounded connect can test. An empty list says the
profile needs none. Nothing here connects; the live probe belongs to the Router.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Final

_LABEL: Final = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
_PORT: Final = re.compile(r"[0-9]{1,5}")
_FORM: Final = "`<host>:<port>` (a DNS name, an IPv4 address or `[<IPv6>]`, and a port 1-65535)"


def shown(value: object) -> str:
    """*value* as an error names it: a scalar as written, a container by its type alone
    (a few nested YAML aliases can spell out to gigabytes)."""
    return type(value).__name__ if isinstance(value, (dict, list, set, tuple)) else repr(value)


def _host_problem(host: str) -> str | None:
    if host.startswith("["):
        if not host.endswith("]"):
            return "an IPv6 address needs its closing `]`"
        if "%" in host:
            return "an IPv6 zone id names one machine's interface, not an endpoint"
        try:
            ipaddress.IPv6Address(host[1:-1])
        except ValueError:
            return f"{host[1:-1]!r} is not an IPv6 address"
        return None
    if host and all(c.isdigit() or c == "." for c in host):
        try:
            ipaddress.IPv4Address(host)
        except ValueError:
            return f"{host!r} is not an IPv4 address"
        return None
    labels = host.split(".")
    if not host or len(host) > 253 or not all(_LABEL.fullmatch(label) for label in labels):
        return f"{host!r} is not a DNS name"
    return None


def entry_problem(entry: object) -> str | None:
    """Why one `reach:` entry is malformed, or None."""
    if not isinstance(entry, str):
        return f"{shown(entry)} is not a string"
    host, colon, port = entry.rpartition(":")
    if not colon or not host or "]" in port:
        return f"{entry!r} names no port: write {_FORM}"
    if not _PORT.fullmatch(port) or not 1 <= int(port) <= 65535:
        return f"{entry!r}: the port must be 1-65535; write {_FORM}"
    why = _host_problem(host)
    return None if why is None else f"{entry!r}: {why}; write {_FORM}"


def profiles_problem(profiles: object) -> str | None:
    """Why a `profiles:` block cannot be read for its `reach:` keys, or None: absent, or a
    mapping from a name to a mapping (or to nothing)."""
    if profiles is None:
        return None
    if not isinstance(profiles, dict):
        return f"`profiles:` must be a mapping from a name to a profile, got {shown(profiles)}"
    bad = [
        f"profile `{name}` must be a mapping, got {shown(entry)}"
        for name, entry in profiles.items()
        if entry is not None and not isinstance(entry, dict)
    ]
    return "; ".join(bad) or None


def reach_problem(entry: object) -> str | None:
    """Why the profile *entry*'s `reach:` is malformed, or None: absent, or a list of
    well-formed endpoints (empty included). Every malformed entry is named. The shape of
    `fr.ops.profile.gates_problem`."""
    if not isinstance(entry, dict) or "reach" not in entry:
        return None
    reach = entry["reach"]
    if not isinstance(reach, list):
        return f"`reach:` must be a list of {_FORM}, got {shown(reach)}"
    bad = [why for item in reach if (why := entry_problem(item)) is not None]
    return "; ".join(f"`reach:` entry {why}" for why in bad) or None
