"""How young a session must be for a restart to leave it alone.

Spec 2026-12-01-restart-fresh-sessions R2: one constant that both the wave driver's
post-merge restart (``fr.triage``) and the herdr restart engine (``fr_herdr.restart``)
read. It lives outside ``fr.triage`` because ``fr_herdr`` imports ``fr`` but never
``fr.triage``, and the driver modules may not import ``fr_dispatch``: a plain ``fr``
module is the one place both can reach.

A session started this recently may still be loading, or be between accepting its
brief and its first turn, so it can read idle; restarting it then loses its work and
its name (super-fr#1843).
"""

from __future__ import annotations

from datetime import timedelta

FRESH_SESSION_GRACE = timedelta(minutes=10)
