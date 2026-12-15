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
    `docs/acceptance/`, a closed-out feature's below `implemented/`): *root* itself under
    `repo`, else *dest*, holding every feature of `origin/fr` under the name it had under
    `repo`, when it was there. What was recorded after a merge is left out. Raises
    `OwnRootError` when the tree cannot be read or holds no artifact (a test never passes
    over an empty tree, R26), and when two features hold the same path, naming both: one
    would shadow the other, and which one a test read would depend on a sort order."""
    if not is_quiet(root):
        return root
    from fr.artifacts.clean_layout import FEATURE_KINDS, CleanFeature
    from fr.artifacts.layout import layout_for, layout_over
    from fr.artifacts.paths import KIND_DIRS
    from fr.artifacts.registry import closed_out
    from fr.settings import SettingsError

    try:
        layout = layout_for(root, read_only=True)
        features = layout.features()
    except SettingsError as exc:
        raise OwnRootError(f"{exc} (run `git fetch origin fr fr-config`)") from exc
    repo = layout_over(dest, "repo")
    held: dict[Path, str] = {}
    for feature in features:
        assert isinstance(feature, CleanFeature)
        file = feature.entry.file
        was = file.formerly if file is not None else None
        olds = {
            "spec": {feature.id: was.spec} if was is not None and was.spec else {},
            "plan": was.plans if was is not None else {},
            "run": was.runs if was is not None else {},
            "debug": was.debug if was is not None else {},
        }
        for kind in sorted(FEATURE_KINDS & set(KIND_DIRS)):
            per = {"plan": "plan", "journal-plans": "plan", "journal-debug": "debug"}.get(kind)
            for name, source in layout.held(kind, feature=feature.id).items():
                bare = name.partition("--")[2] if per else name[len("2026-01-") :]
                if per is not None:
                    old = olds[per].get(bare)
                elif kind in ("spec", "acceptance-fragment", "journal-specs", "change"):
                    old = olds["spec"].get(name)
                else:
                    old = olds["run"].get(bare)
                there = kind.replace("journal-", "journal-archived-", 1)
                there = there if there != kind else f"{kind}-archived"
                done = closed_out(feature.records) and there in KIND_DIRS
                target = repo.path(there if done else kind, str(old or name))
                if target in held:
                    raise OwnRootError(
                        f"{target.relative_to(dest)} is in two features of {ARTIFACT_REF}, "
                        f"{held[target]} and {feature.id}: one would shadow the other"
                    )
                held[target] = feature.id
                target.parent.mkdir(parents=True, exist_ok=True)
                if source.is_dir():
                    shutil.copytree(source, target)
                else:
                    shutil.copyfile(source, target)
    if not held:
        raise OwnRootError(
            f"{ARTIFACT_REF} holds no artifact in any feature root: a test of this repo's own "
            "artifacts has nothing to read; run `git fetch origin fr fr-config`"
        )
    return dest
