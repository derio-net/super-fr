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


def _archived_dirs() -> list[tuple[str, str]]:
    """(live directory, archived directory) for every kind with an `implemented/` form
    (`plan-archived` archives `plan`, `journal-archived-plans` archives `journal-plans`),
    the longest live directory first. The legacy `archived-*` forms are not the archive
    under `repo`, so they are left out."""
    from fr.artifacts.paths import KIND_DIRS

    pairs = {
        KIND_DIRS[live]: KIND_DIRS[kind]
        for kind in KIND_DIRS
        if "-archived" in kind
        and "-legacy-" not in kind
        and (live := kind.replace("-archived", "")) in KIND_DIRS
    }
    return sorted(pairs.items(), key=lambda p: len(p[0]), reverse=True)


def _as_archived(rel: str) -> str | None:
    """*rel*'s path in the `repo` archive, or None when its kind has no archived form."""
    for live, archived in _archived_dirs():
        if rel.startswith(f"{live}/"):
            return f"{archived}/{rel[len(live) + 1 :]}"
    return None


def _repo_layout(feature: Path, rel: Path) -> Path:
    """Where `repo` keeps *rel* of *feature* (a feature root of `origin/fr`): under quiet an
    archived artifact sits at its live path and the root's `merged.yaml` says it is archived
    (`closeout: true` for the whole root; a moved root's `archived:` plans, with their plan
    journals), so it goes back below `implemented/`; anything else stays where it is."""
    from fr.artifacts.paths import KIND_DIRS
    from fr.placement.merged import read_cache

    records, _ = read_cache(feature)
    text = rel.as_posix()
    if any(r.closeout for r in records):
        moved = _as_archived(text)
        return Path(moved) if moved is not None else rel
    plans = {name for r in records if r.moved for name in r.archived}
    for name in plans:
        if text.startswith(f"{KIND_DIRS['plan']}/{name}/") or text == (
            f"{KIND_DIRS['journal-plans']}/{name}.md"
        ):
            moved = _as_archived(text)
            return Path(moved) if moved is not None else rel
    return rel


def own_artifact_root(root: Path, dest: Path) -> Path:
    """A directory laid out as the repo keeps artifacts under `repo` (`docs/fr/`,
    `docs/acceptance/`, archived artifacts below `implemented/`): *root* itself under
    `repo`, else *dest*, holding every feature root of `origin/fr`, read through the view
    (`fr.artifacts.paths.read_space`). Raises
    `OwnRootError` when the tree cannot be read or holds no artifact (a test never passes
    over an empty tree, R26), and when two feature roots hold the same path, naming both:
    one would shadow the other, and which one a test read would depend on a sort order."""
    if not is_quiet(root):
        return root
    from fr.artifacts.bookkeeping import MERGE_RECORDS
    from fr.artifacts.paths import FEATURE_OWNER, read_space
    from fr.settings import SettingsError

    try:
        space = read_space(root)
    except SettingsError as exc:
        raise OwnRootError(f"{exc} (run `git fetch origin fr fr-config`)") from exc
    features = space.root / "features"
    try:  # no `features/` at all is an empty tree, refused below
        roots = sorted(p for p in features.iterdir() if p.is_dir()) if features.exists() else []
    except OSError as exc:
        raise OwnRootError(
            f"{ARTIFACT_REF}'s feature roots cannot be read ({exc}): run "
            "`git fetch origin fr fr-config` (checkout with fetch-depth: 0)"
        ) from exc
    held: dict[Path, str] = {}
    for feature in roots:
        for source in sorted(p for p in feature.rglob("*") if p.is_file()):
            rel = source.relative_to(feature)
            # the root's own records (owner, base, heads, merge record): every merged root
            # holds them, so they are no artifact of the flattened tree
            if len(rel.parts) == 1 and rel.parts[0] in {
                FEATURE_OWNER,
                "BASE",
                "HEADS",
                MERGE_RECORDS,
            }:
                continue
            rel = _repo_layout(feature, rel)
            if rel in held:
                raise OwnRootError(
                    f"{rel} is in two feature roots of {ARTIFACT_REF}, {held[rel]} and "
                    f"{feature.name}: one would shadow the other; leave it in one"
                )
            held[rel] = feature.name
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    if not held:
        raise OwnRootError(
            f"{ARTIFACT_REF} holds no artifact in any feature root: a test of this repo's own "
            "artifacts has nothing to read; run `git fetch origin fr fr-config`"
        )
    return dest
