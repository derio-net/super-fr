"""The environment of a command that must not see a forge token: the release scripts' and the
change-fragment gate's git reads, the release program, and fr's offline gate decision.

Stdlib only, so it runs under `uv run --no-project`."""

from __future__ import annotations

import os

AUTH_ENV_VARS = (
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN",
    "FR_RELEASE_STATUS_TOKEN",  # release.yml's workflow token for the merged-PR read
)


def credential_free_env() -> dict[str, str]:
    """This process's environment minus every forge credential."""
    return {k: v for k, v in os.environ.items() if k not in AUTH_ENV_VARS}
