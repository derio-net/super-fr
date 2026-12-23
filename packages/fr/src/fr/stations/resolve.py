"""The two readers (spec 2026-12-batch-station-bindings R2-R4, R9).

- `load_stations(root)`: the shipped stations, with the repo's `.fr/stations.yaml` over them
  (a repo entry replaces the shipped station of its name whole; a new name adds one). The
  repo file selects access, so it is read through `fr.config.degraded.usable_text`: under
  quiet and stealth only from a protected configuration branch.
- `load_host(path)`: the host's `hosts.yaml`, never in a repo (`default_host_path`).
- `space_name(root)`: this checkout's space as a host's `spaces:` names it.
"""

from __future__ import annotations

from pathlib import Path

from fr.stations.model import HostFile, Station, StationsError, parse_host, parse_stations

KIND = "stations"
"""The shipped-defaults kind, and the configuration file's `SPACE_FILES` key."""
WHAT = "read the repo's stations, which select access"


def shipped_stations() -> dict[str, Station]:
    """The stations fr ships, from the first shipped source holding them (`fr._shipped`)."""
    from fr import _shipped

    for directory in _shipped.shipped_dirs(KIND, packaged=_shipped.packaged_kind_dir(KIND)):
        path = directory / f"{KIND}.yaml"
        if path.is_file():
            return dict(parse_stations(path.read_bytes(), str(path)).stations)
    raise StationsError("no shipped stations: this fr install is missing defaults/stations/")


def load_stations(root: Path) -> dict[str, Station]:
    """This checkout's stations by name. Raises `StationsError` on a malformed file and a
    `SettingsError` when fr cannot tell which file to use (never read as no file)."""
    from fr.config.degraded import usable_text
    from fr.config.space import config_space, rel

    space = config_space(Path(root))
    stations = shipped_stations()
    text = usable_text(space, KIND, WHAT)
    if text is not None:
        where = rel(KIND) if space.ref is None else f"{rel(KIND)} on {space.ref}"
        stations.update(parse_stations(text, where).stations)
    return stations


def default_host_path() -> Path:
    """`hosts.yaml` beside fr's other host files (`$XDG_CONFIG_HOME/fr/`, else
    `~/.config/fr/`), as `models.yaml`."""
    from fr.models import xdg_config_home

    return xdg_config_home() / "fr" / "hosts.yaml"


def load_host(path: Path) -> HostFile | None:
    """The host file at *path*, or None when there is none. Raises `StationsError` on one
    fr cannot read or use."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise StationsError(f"{path}: cannot be read: {exc}") from exc
    return parse_host(data, str(path))


def _origin(root: Path) -> str | None:
    """The origin's URL as git uses it (`insteadOf` applied), or None: there is no such
    remote. Raises `StationsError` when git cannot say."""
    from fr.git import GitUnavailableError, git_answer

    try:
        done = git_answer(root, "remote", "get-url", "origin")
    except GitUnavailableError as exc:
        raise StationsError(f"cannot read this repo's origin: {exc}") from exc
    if done.returncode == 2:  # git: no such remote
        return None
    if done.returncode != 0:
        raise StationsError(f"cannot read this repo's origin: {done.stderr.strip()}")
    return done.stdout.strip() or None


def space_name(root: Path) -> str | None:
    """This checkout's space as `<owner>/<repo>` (its origin), or under stealth its tracking
    ref as `<owner>/<repo>@<branch>`. None when it has no forge name (no origin, or an
    origin or tracking repo that is a local path)."""
    from fr._hosts import slug_from_url
    from fr.config.space import config_space
    from fr.placement.stealth import is_local, parse_ref

    space = config_space(Path(root))
    if space.tracking is None:
        url, at = _origin(Path(root)), ""
    else:
        ref = parse_ref(space.tracking)
        url, at = ref.repo, f"@{ref.branch}"
    slug = None if url is None or is_local(url) else slug_from_url(url)
    return None if slug is None else f"{slug.removesuffix('.git')}{at}"
