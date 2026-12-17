"""Which terminal host the environment names (spec 2026-12-herdr-core-runner R2).

The one rule every caller uses: `HERDR_ENV=1` is classic herdr (also when
`HC_TERMINAL_ID` is set, so a classic session started inside hc stays classic), else a
set `HC_TERMINAL_ID` is hc, else none.
"""

from __future__ import annotations

import os
from typing import Literal

Host = Literal["herdr", "hc"]


def host_from_env() -> Host | None:
    if os.environ.get("HERDR_ENV") == "1":
        return "herdr"
    if os.environ.get("HC_TERMINAL_ID"):
        return "hc"
    return None
