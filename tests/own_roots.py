"""Where a test reads this repo's own fr artifacts and configuration (spec
2026-12-09-quiet-cutover R25, R26).

Under `repo` they are in the checkout. Under `quiet` they are not: the artifacts live on
`origin/fr` and the configuration (`.fr/`) on `origin/fr-config`, so a checkout of the
product branch holds neither. `own_artifact_root` and `own_config_root` give a test a root
that holds them either way, and **fail** (`OwnRootError`, naming the fetch) when the ref a
quiet repo needs was not fetched: a test never passes over an empty tree.

The configuration is exported as bytes into a session directory. A test that RUNS a file of
it (the scenarios run `.fr/candidate-install`) runs a test job's own code at the PR's
privilege, the same as the suite itself: the job holds a read-only token and no secret. The
export is not the guarded tip of `fr.config.tip`, which exists for fr's own runs of
configuration against a protected branch.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

CONFIG_REF = "origin/fr-config"
ARTIFACT_REF = "origin/fr"
_PLACEMENT = re.compile(r"""^placement:[ \t]*["']?([A-Za-z]+)["']?[ \t]*(?:#.*)?$""", re.M)


class OwnRootError(Exception):
    """The repo is quiet (or looks it) and the ref its files are on cannot be read."""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)


def _ref_exists(root: Path, ref: str) -> bool:
    return _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").returncode == 0


def is_quiet(root: Path) -> bool:
    """Whether `origin/fr-config`'s switch says quiet. Raises `OwnRootError` when
    `origin/fr` holds artifacts but `origin/fr-config` is not fetched."""
    shown = _git(root, "show", f"{CONFIG_REF}:.fr/settings.yaml")
    if shown.returncode == 0:
        match = _PLACEMENT.search(shown.stdout.decode("utf-8", "replace"))
        return match is not None and match.group(1) == "quiet"
    if (
        _ref_exists(root, ARTIFACT_REF)
        and _git(root, "cat-file", "-e", f"{ARTIFACT_REF}:features").returncode == 0
    ):
        raise OwnRootError(
            f"{ARTIFACT_REF} holds fr's artifacts but {CONFIG_REF} was not fetched: run "
            f"`git fetch origin fr-config fr` (checkout with fetch-depth: 0)"
        )
    return False


def own_config_root(root: Path, dest: Path) -> Path:
    """A directory whose `.fr/` is this repo's configuration: *root* itself under `repo`,
    else *dest*, holding `.fr/` exported from `origin/fr-config`."""
    if not is_quiet(root):
        return root
    archive = subprocess.run(
        ["git", "archive", "--format=tar", CONFIG_REF, ".fr"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    if archive.returncode != 0:
        raise OwnRootError(
            f"{CONFIG_REF} has no .fr/: run `git fetch origin fr-config` "
            f"({archive.stderr.decode('utf-8', 'replace').strip()})"
        )
    dest.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(
        ["tar", "-x", "-C", str(dest)], input=archive.stdout, capture_output=True, check=False
    )
    if done.returncode != 0:
        raise OwnRootError(f"could not unpack {CONFIG_REF}: {done.stderr.decode().strip()}")
    return dest


def own_artifact_root(root: Path, dest: Path) -> Path:
    """A directory laid out as the repo keeps artifacts under `repo` (`docs/fr/`,
    `docs/acceptance/`): *root* itself under `repo`, else *dest*, holding every feature
    root of `origin/fr`, read through the view (`fr.artifacts.paths.read_space`), merged
    in feature-id order (the first feature to hold a path wins)."""
    if not is_quiet(root):
        return root
    from fr.artifacts.paths import read_space
    from fr.settings import SettingsError

    try:
        space = read_space(root)
    except SettingsError as exc:
        raise OwnRootError(f"{exc} (run `git fetch origin fr fr-config`)") from exc
    features = space.root / "features"
    dest.mkdir(parents=True, exist_ok=True)
    for feature in sorted(p for p in features.iterdir() if p.is_dir()):
        for source in sorted(p for p in feature.rglob("*") if p.is_file()):
            rel = source.relative_to(feature)
            if rel.parts[0] in {"OWNER", "BASE", "HEADS"} and len(rel.parts) == 1:
                continue
            target = dest / rel
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
    return dest
