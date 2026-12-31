"""The option grammars of the commands that run another command: `env`, `nice`, `uv run` and
`fr hosts run`.

One home for the two readers of a command line, `fr.capacity.parallel` (how many workers does
it ask for?) and `fr.run.telemetry` (which program does it run?). Imports nothing of `fr`.

Each set holds the options whose value is the NEXT word, from the command's own `--help`.
`--flag=value` and `-wvalue` are one word and need no entry.
"""

from __future__ import annotations

from collections.abc import Sequence

ENV_VALUED = frozenset({"-u", "--unset", "-C", "--chdir", "-P"})
"""`env`, without `-S`, whose value is itself a command line."""
NICE_VALUED = frozenset({"-n", "--adjustment"})
HOSTS_RUN_VALUED = frozenset({"--cpus", "--wait"})
UV_GLOBAL_VALUED = frozenset(
    {"--cache-dir", "--color", "--allow-insecure-host", "--directory", "--project", "--config-file"}
)
"""`uv`'s own, which may stand before `run`."""
UV_RUN_VALUED = frozenset(
    {
        *UV_GLOBAL_VALUED,
        *("--extra", "--no-extra", "--group", "--no-group", "--only-group", "--env-file"),
        *("-w", "--with", "--with-editable", "--with-requirements", "--package"),
        *("--python-platform", "--index", "--default-index", "-i", "--index-url"),
        *("--extra-index-url", "-f", "--find-links", "--index-strategy", "--keyring-provider"),
        *("-P", "--upgrade-package", "--upgrade-group", "--resolution", "--prerelease"),
        *("--fork-strategy", "--exclude-newer", "--exclude-newer-package"),
        *("--no-sources-package", "--reinstall-package", "--link-mode", "-C", "--config-setting"),
        *("--config-settings-package", "--no-build-isolation-package", "--no-build-package"),
        *("--no-binary-package", "--refresh-package", "-p", "--python", "--python-preference"),
    }
)


def skip_options(words: Sequence[str], i: int, valued: frozenset[str]) -> int:
    """The index of the first word after the options at *i*, with *valued* those that take the
    next word: a `--` ends them and is skipped too."""
    while i < len(words) and words[i].startswith("-") and words[i] != "-":
        word = words[i]
        if word == "--":
            return i + 1
        i += 2 if word in valued else 1
    return i
