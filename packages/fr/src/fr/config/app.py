"""Whether a repository has the configuration app (spec 2026-12-09-quiet-cutover R21-R23).

The app opens a configuration change's pull request through the workflow
`fr-config-change.yml`, which fr dispatches. A repo has it when its default branch holds
that workflow and the repository variable `FR_CONFIG_APP_ID` is set (the setup command,
`scripts/setup-config-app.sh`, creates both). fr reads the two and nothing else: the app's
key is a secret of the environment `fr-config-app`, which only the default branch's workflow
can read, and no fr command asks for it (R22, R23)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from fr.ghclient import GhClient

WORKFLOW_FILE: Final = "fr-config-change.yml"
"""The workflow's name, as `dispatch_workflow` takes it."""

WORKFLOW_PATH: Final = f".github/workflows/{WORKFLOW_FILE}"
"""Where the setup command adds it on the default branch."""

ENVIRONMENT: Final = "fr-config-app"
"""The environment that holds the app's key; its branch policy allows only the default
branch, and the workflow's job names it."""

APP_VARIABLE: Final = "FR_CONFIG_APP_ID"
"""The repository variable that says the app is installed here."""

_CACHE: dict[str, bool] = {}


def reset_cache() -> None:
    """Forget what this command read (the tests' seam)."""
    _CACHE.clear()


def app_available(client: GhClient, repo: str) -> bool:
    """True when *repo*'s default branch holds the workflow and `FR_CONFIG_APP_ID` is set.
    A forge that cannot answer (glab, tea, a refused read) is "no app": fr then opens the
    pull request itself, as it did before the app. Read once per command and repo."""
    if repo in _CACHE:
        return _CACHE[repo]
    found = app_status(client, repo) is True
    _CACHE[repo] = found
    return found


def app_status(client: GhClient, repo: str, *, workflow_present: bool | None = None) -> bool | None:
    """Installed, missing, or unreadable. A caller with the default tree may supply the
    workflow's presence directly rather than rely on the forge's fail-soft file probe."""
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS

    # A malformed answer (not JSON, not the expected shape) is unknown, never a crash.
    errors: tuple[type[Exception], ...] = (
        UnsupportedForgeOperation,
        *FORGE_ERRORS,
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    )
    try:
        if workflow_present is None:
            workflow_present = client.file_exists(repo, WORKFLOW_PATH)
        return workflow_present and bool(client.repo_variable(repo, APP_VARIABLE))
    except errors:
        return None
