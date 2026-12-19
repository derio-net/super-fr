"""Whether this process runs in CI: the one answer, in a leaf module.

Stdlib only and imports no other `fr` module, so `fr.git` and `fr.artifacts.trigger`
can both read it without a cycle.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Final

CI_ENV_VARS: Final[tuple[str, ...]] = (
    "CI",
    "GITHUB_ACTIONS",
    "GITLAB_CI",
    "BUILDKITE",
    "JENKINS_URL",
    "TF_BUILD",
    "TEAMCITY_VERSION",
    "CIRCLECI",
)
"""Environment markers that mean "this is automation, not an operator".

`CI` alone was the whole test (review r5-e8). Every provider here sets `CI`
*as well*, so this is belt-and-braces rather than a fix for a known escape —
but the cost of a wrongly-interactive verdict is an unexpected commit in a
runner's checkout, and the cost of the list is one dict lookup per name. Each
is read with the same truthiness rule as `CI`: a marker set to `false`/`0` is
someone explicitly saying "not CI", and is honoured.

Pinned literally by `tests/unit/test_migration_trigger.py` so adding one means
arguing for it in a diff.
"""

CI_FALSY: Final[frozenset[str]] = frozenset({"", "0", "false", "no", "off"})


def ci_truthy(environ: Mapping[str, str], name: str) -> bool:
    return (environ.get(name) or "").strip().lower() not in CI_FALSY


def in_omp(environ: Mapping[str, str]) -> bool:
    """The extension's pin or omp's own shell marker, not a generic Pi session."""
    return environ.get("FR_HARNESS") == "omp" or bool(environ.get("OMP_BASH_SESSION"))


def in_ci(env: Mapping[str, str] | None = None) -> bool:
    """omp sets CI even in a persistent checkout. Provider markers still win there."""
    environ = os.environ if env is None else env
    return any(
        ci_truthy(environ, name) and (name != "CI" or not in_omp(environ)) for name in CI_ENV_VARS
    )
