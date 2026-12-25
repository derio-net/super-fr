"""Mechanical writer for devcontainer profiles (driven by the fr-init skill).

Writes three things per profile, under the `repo` placement (under quiet it writes
nothing and prints the first two; under stealth it refuses):
  - .devcontainer/<profile>/devcontainer.json  (committed)
  - .fr/profiles.yaml entry                    (committed)
  - ~/.config/fr/secrets/<repo>/<profile>.env  (host-only placeholders;
    existing operator values are NEVER overwritten — only missing keys
    are appended as commented placeholders)
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal

import yaml

from fr._hosts import HostBackend
from fr.git import is_ignored
from fr.git_policy.templates import fr_message
from fr.isolation.types import (
    IsolationError,
    harden_secret_file,
    repo_cache_name,
    secrets_env_file,
)
from fr.plan_validator_wrapper import (
    ValidatorWrapperError,
    ensure_validator_wrapper,
    plans_dir_exists,
)

if TYPE_CHECKING:
    from fr.config.space import ConfigSpace

# Pinned to an LTS tag, NOT the floating `:ubuntu`. The floating tag now
# resolves to Ubuntu "resolute", where the docker-in-docker feature fails to
# install (`moby` packages absent), breaking any profile scaffolded with
# `--tool docker-in-docker`. Pinning also keeps isolation workspaces
# reproducible. See super-fr#300.
BASE_IMAGE = "mcr.microsoft.com/devcontainers/base:ubuntu-24.04"

# What uv calls a project's environment INSIDE the container. The worktree is
# bind-mounted, and uv defaults to `<project>/.venv` on both sides of that
# mount — one path, two operating systems. A venv's interpreter link is only
# valid where it was made, so host and container each found the other's
# "broken" and replaced it on every alternation, which fr's exec-bridge
# discipline makes the normal case.
#
# RELATIVE on purpose: uv resolves a relative value against each project's own
# root, so every project gets its own. An absolute path is ONE directory shared
# by every project in the container — tried during review of this fix, with two
# independent projects: nothing was destroyed, but project `a` could import a
# package only `b` declared, i.e. tests passing on an undeclared dependency.
# Hidden (pytest's default `norecursedirs` skips `.*`), and uv writes its own
# `.gitignore: *` inside, so it never shows up in git, ruff or a reap check.
# It stays on the bind mount, which is exactly as fast as `.venv` was before.
UV_CONTAINER_PROJECT_ENV = ".venv-container"


# Known tool → devcontainer feature mapping (gh#574, spec §3.A). A tool NOT in
# this table is REFUSED by `resolve_tools` — it used to be recorded in the
# profile's notes and silently left uninstalled; `--feature <ref>` is the
# escape hatch for anything the table does not know. Tools that share a feature
# ref (java, maven) merge their options into ONE feature entry.
@dataclass(frozen=True)
class ToolSpec:
    """One `--tool` name: its devcontainer feature, the options it always sets,
    and the option key a `<tool>@<version>` writes."""

    feature: str
    options: Mapping[str, object] = field(default_factory=lambda: MappingProxyType({}))
    version_option: str = "version"


JAVA_FEATURE = "ghcr.io/devcontainers/features/java:1"

KNOWN_TOOLS: dict[str, ToolSpec] = {
    "uv": ToolSpec("ghcr.io/jsburckhardt/devcontainer-features/uv:1"),
    "node": ToolSpec("ghcr.io/devcontainers/features/node:1"),
    "python": ToolSpec("ghcr.io/devcontainers/features/python:1"),
    "go": ToolSpec("ghcr.io/devcontainers/features/go:1"),
    "rust": ToolSpec("ghcr.io/devcontainers/features/rust:1"),
    "kubectl": ToolSpec("ghcr.io/devcontainers/features/kubectl-helm-minikube:1"),
    "docker-in-docker": ToolSpec("ghcr.io/devcontainers/features/docker-in-docker:2"),
    "terraform": ToolSpec("ghcr.io/devcontainers/features/terraform:1"),
    "java": ToolSpec(JAVA_FEATURE),
    # `installMaven` is a JSON boolean — the java feature's own manifest types it so.
    "maven": ToolSpec(
        JAVA_FEATURE,
        options=MappingProxyType({"installMaven": True}),
        version_option="mavenVersion",
    ),
}


def parse_tool(arg: str) -> tuple[str, str | None]:
    """`<tool>[@<version>]` → (name, version or None). An empty name, an empty
    version, whitespace in the version, or a second `@` is refused."""
    name, sep, version = arg.partition("@")
    if not name or (sep and not version) or "@" in version or any(c.isspace() for c in version):
        raise IsolationError(f"--tool {arg!r} is malformed — expected <tool> or <tool>@<version>.")
    return name, (version if sep else None)


def _untagged(ref: str) -> str:
    """A feature ref without its `:tag` / `@digest` (only in the last path
    segment, so a registry `host:port` survives)."""
    head, slash, last = ref.rpartition("/")
    last = last.partition("@")[0].partition(":")[0]
    return f"{head}{slash}{last}"


def _set_option(
    resolved: dict[str, dict[str, object]], ref: str, key: str, value: object, origin: str
) -> None:
    opts = resolved.setdefault(ref, {})
    if key in opts and opts[key] != value:
        raise IsolationError(
            f"conflicting values for {ref} option {key!r}: {opts[key]!r} and {value!r} "
            f"(from {origin}) — pass one."
        )
    opts[key] = value


def resolve_tools(tools: list[str], features: list[str]) -> dict[str, dict[str, object]]:
    """Resolve `--tool` / `--feature` args to devcontainer `features` (ref → options).

    Pure, and meant to run BEFORE anything is written: an unknown tool raises
    IsolationError naming the known set and pointing at `--feature`.
    """
    parsed = [(arg, *parse_tool(arg)) for arg in tools]
    unknown = [name for _, name, _ in parsed if name not in KNOWN_TOOLS]
    if unknown:
        hints = [f"did you mean {u.lower()!r}?" for u in unknown if u.lower() in KNOWN_TOOLS]
        hint = f" ({'; '.join(hints)})" if hints else ""
        raise IsolationError(
            f"unknown --tool {', '.join(repr(u) for u in unknown)}{hint} — known tools: "
            f"{', '.join(sorted(KNOWN_TOOLS))}. For anything else pass the devcontainer "
            "feature ref directly with --feature <ref>."
        )
    resolved: dict[str, dict[str, object]] = {}
    for arg, name, version in parsed:
        spec = KNOWN_TOOLS[name]
        resolved.setdefault(spec.feature, {})
        for key, value in spec.options.items():
            _set_option(resolved, spec.feature, key, value, arg)
        if version is not None:
            _set_option(resolved, spec.feature, spec.version_option, version, arg)
    for ref in features:
        if not ref or any(c.isspace() for c in ref):
            raise IsolationError(
                f"--feature {ref!r} is not a feature ref — it must be non-empty and "
                "contain no whitespace."
            )
        # A known tool's feature at ANOTHER tag (or untagged) would add a second
        # copy of the same feature; the identical ref merges as before.
        shadowed = sorted(
            name
            for name, spec in KNOWN_TOOLS.items()
            if ref != spec.feature and _untagged(ref) == _untagged(spec.feature)
        )
        if shadowed:
            raise IsolationError(
                f"--feature {ref!r} is a known tool's feature at another tag — use "
                f"{' or '.join(f'--tool {n}' for n in shadowed)} (with @<version> to pin it)."
            )
        resolved.setdefault(ref, {})
    return resolved


# A plausible Java major; anything outside is a miss, never a pin.
JAVA_MAJOR_RANGE = range(6, 41)


def _java_major(raw: str) -> str | None:
    """The Java major in a version string, or None (p4r-f1/f2).

    A `+javaN` suffix (graalvm) wins. Otherwise the first number that does NOT
    continue a word — so `openjdk64-11.0.2` is 11 and `semeru-openj9-17` is 17 —
    with `1.N` read as N. A major outside JAVA_MAJOR_RANGE is a miss."""
    suffix = re.search(r"\+java(\d+)", raw)
    if suffix:
        major = suffix.group(1)
    else:
        m = re.search(r"(?<![A-Za-z0-9])(\d+)(?:\.(\d+))?", raw)
        if not m:
            return None
        major = m.group(2) if m.group(1) == "1" and m.group(2) else m.group(1)
    return major if int(major) in JAVA_MAJOR_RANGE else None


def _java_from_java_version(text: str) -> str | None:
    return _java_major(text.strip().splitlines()[0]) if text.strip() else None


def _java_from_sdkmanrc(text: str) -> str | None:
    for line in text.splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key.strip() == "java":
            return _java_major(value)
    return None


def _java_from_tool_versions(text: str) -> str | None:
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "java":
            return _java_major(parts[1])
    return None


# pom.xml: maven-compiler-plugin `<configuration>` children first (build/plugins,
# then build/pluginManagement/plugins), then root `<properties>` keys, which
# only feed the plugin's defaults — Maven's own precedence (spec §3.A, p4r-f3).
# Profile-scoped properties are deliberately not read.
POM_JAVA_PROPERTIES = (
    "maven.compiler.release",
    "maven.compiler.target",
    "maven.compiler.source",
    "java.version",
)
POM_COMPILER_PLUGIN_KEYS = ("release", "target")


def _local(tag: object) -> str:
    """An element tag without its `{namespace}`."""
    return str(tag).rpartition("}")[2]


def _child(elem: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in elem if _local(c.tag) == name), None)


def _text(elem: ET.Element | None) -> str:
    return (elem.text or "").strip() if elem is not None else ""


def _java_from_pom(path: Path) -> tuple[str, str] | None:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError, OSError:
        return None
    props_elem = _child(root, "properties")
    props = {_local(c.tag): _text(c) for c in props_elem} if props_elem is not None else {}

    def resolve(value: str) -> str | None:
        # ONE level of `${property}` indirection; anything deeper is skipped.
        m = re.fullmatch(r"\$\{([^}]+)\}", value)
        if m:
            value = props.get(m.group(1), "")
        return None if not value or "${" in value else _java_major(value)

    candidates: list[tuple[str, str]] = []
    build = _child(root, "build")
    management = _child(build, "pluginManagement") if build is not None else None
    for parent in (build, management):
        plugins = _child(parent, "plugins") if parent is not None else None
        for plugin in plugins if plugins is not None else ():
            config = _child(plugin, "configuration")
            if _text(_child(plugin, "artifactId")) != "maven-compiler-plugin" or config is None:
                continue
            for key in POM_COMPILER_PLUGIN_KEYS:
                source = f"pom.xml maven-compiler-plugin {key}"
                candidates.append((_text(_child(config, key)), source))
    candidates += [(props.get(key, ""), f"pom.xml {key}") for key in POM_JAVA_PROPERTIES]
    for value, source in candidates:
        major = resolve(value)
        if major:
            return major, source
    return None


# Version files in precedence order; the root pom.xml is consulted after them.
JAVA_VERSION_FILES = (
    (".java-version", _java_from_java_version),
    (".sdkmanrc", _java_from_sdkmanrc),
    (".tool-versions", _java_from_tool_versions),
)


def detect_java_version(repo_root: Path) -> tuple[str, str] | None:
    """The project's Java major and where it came from, or None (gh#574).

    Deterministic sources only — version files, then the root pom.xml. Project
    notes (README, CI setup-java) need judgement and belong to the fr-init
    skill, which passes `--tool java@<major>` explicitly. Never raises.
    """
    for name, parse in JAVA_VERSION_FILES:
        try:
            text = (repo_root / name).read_text()
        except OSError, UnicodeDecodeError:
            continue
        major = parse(text)
        if major:
            return major, name
    pom = repo_root / "pom.xml"
    return _java_from_pom(pom) if pom.is_file() else None


# Profile names `fr isolation` gives a meaning of its own: a legacy state with
# no `target` infers its mode from the recorded profile (types.py), so a real
# devcontainer profile by either name would be routed to the wrong target
# (spec §3.C, journal p3-f1-reserve-external-profile).
RESERVED_PROFILES: frozenset[str] = frozenset({"host", "external"})

GH_FEATURE = "ghcr.io/devcontainers/features/github-cli:1"

# No official devcontainer feature exists for glab or tea (confirmed against
# the containers.dev registry during the multi-backend design's research —
# only an unrelated "gitlab-ci-local" runner feature turned up). `None` here
# means "no feature — install via POST_CREATE instead" (see
# HOST_CLI_PINS below). See docs/fr/specs/
# 2026-07-09-multi-backend-git-host-adapters-design.md §9.
HOST_CLI_FEATURE: dict[HostBackend, str | None] = {
    "github": GH_FEATURE,
    "gitlab": None,
    "gitea": None,
}

# Versioned + checksummed installs, one asset per supported architecture
# (gh#576, spec 2026-09-23-scaffold-batch-574-576-569 §3.B). Pinned to a
# specific released version, NOT "latest", matching BASE_IMAGE's own
# reproducibility rationale. Only amd64 and arm64 are carried: any other
# architecture fails postCreate loudly, naming itself, before any download.
# Every sha256 was taken from the project's published checksums.txt for the
# pinned version (2026-09-23) — never typed. That they still match is not a
# comment's promise: scripts/check-pinned-clis.py re-downloads every asset and
# .github/workflows/pinned-clis.yml runs it weekly.
HostCliArch = Literal["amd64", "arm64"]


@dataclass(frozen=True)
class HostCliPin:
    """One pinned host CLI: per-arch (url, sha256) and how to install the asset."""

    name: str
    version: str
    assets: Mapping[HostCliArch, tuple[str, str]]
    kind: Literal["tarball", "binary"]
    # tarball only: the executable's path inside the archive (glab 1.107.0: bin/glab,
    # read from the real asset with `tar -tzf`, 2026-09-23).
    tarball_member: str = ""

    def __post_init__(self) -> None:
        if (self.kind == "tarball") != bool(self.tarball_member):
            raise ValueError(
                f"{self.name}: tarball_member is required for, and only for, a tarball"
            )


_GLAB_BASE = "https://gitlab.com/api/v4/projects/gitlab-org%2Fcli/packages/generic/glab/1.107.0"
_TEA_BASE = "https://gitea.com/gitea/tea/releases/download/v0.14.2"

HOST_CLI_PINS: dict[str, HostCliPin] = {
    "gitlab": HostCliPin(
        name="glab",
        version="1.107.0",
        assets=MappingProxyType(
            {
                "amd64": (
                    f"{_GLAB_BASE}/glab_1.107.0_linux_amd64.tar.gz",
                    "eb42f56eb1a789cf4f22aa5960ff0ef60cf1e7fc1295327501f9f59030d5ae2c",
                ),
                "arm64": (
                    f"{_GLAB_BASE}/glab_1.107.0_linux_arm64.tar.gz",
                    "8356e442ed42ff6973cbe267dd7371c65f9b810b01e7d70bb557cd284e7b35ba",
                ),
            }
        ),
        kind="tarball",
        tarball_member="bin/glab",
    ),
    "gitea": HostCliPin(
        name="tea",
        version="0.14.2",
        assets=MappingProxyType(
            {
                "amd64": (
                    f"{_TEA_BASE}/tea-0.14.2-linux-amd64",
                    "be4ab135752825ab223cfa87d30e7f328312a24120b70176b67c1bd4aba19cc3",
                ),
                "arm64": (
                    f"{_TEA_BASE}/tea-0.14.2-linux-arm64",
                    "f201f6ba4136f1129e99e6318af07900c0c16a92030648bd186ff27067b34568",
                ),
            }
        ),
        kind="binary",
    ),
}


def render_host_cli_post_create(pin: HostCliPin) -> str:
    """The POSIX-sh install snippet for `pin` (devcontainer runs it under dash).

    A subshell, so its `exit 1` ends only the snippet — and, being the last
    command of postCreateCommand, sets that command's status.
    """
    dl = f"/tmp/{pin.name}.dl"
    arms = " ".join(
        f"{arch}) url='{url}'; sha='{sha}';;" for arch, (url, sha) in pin.assets.items()
    )
    supported = " ".join(pin.assets)
    if pin.kind == "tarball":
        # A fresh dir of its own, and the exact path the release tarball carries:
        # nothing else sitting in a shared /tmp can be what gets installed (p5r-f2).
        xdir = f"/tmp/{pin.name}-x"
        install = (
            f"rm -rf {xdir} && mkdir -p {xdir} && tar -xzf {dl} -C {xdir} && "
            f"sudo install -m 755 {xdir}/{pin.tarball_member} /usr/local/bin/{pin.name}"
        )
    else:
        install = f"sudo install -m 755 {dl} /usr/local/bin/{pin.name}"
    return (
        "( arch=$(dpkg --print-architecture 2>/dev/null || uname -m); "
        'case "$arch" in x86_64) arch=amd64;; aarch64) arch=arm64;; esac; '
        f'case "$arch" in {arms} '
        f"*) echo \"{pin.name} {pin.version}: unsupported architecture '$arch' "
        f'(supported: {supported})" >&2; exit 1;; esac; '
        f'curl -fsSL "$url" -o {dl} && '
        f'echo "$sha  {dl}" | sha256sum -c - && '
        f"{install} )"
    )


_SUPER_FR_GIT = "git+https://github.com/derio-net/super-fr"

# Every super-fr package that registers an `fr.runners` entry point. This module
# ships in the `fr` wheel, where the workspace's `packages/` does not exist, so
# the set is a literal here; install.sh derives it from the workspace, and
# tests/integration/test_runner_package_lists.py pins both to the entry points
# (#650, #645: a runner missing here is invisible to `uv run fr`).
RUNNER_PACKAGES = ("fr-claude-cloud", "fr-cncd", "fr-herdr")

# Baseline: fr itself plus every runner adapter, installed from the repo's main
# branch at create time.
POST_CREATE = (
    'git config --global --add safe.directory "$PWD" || true; '
    "uv tool install "
    + "".join(f"--with '{_SUPER_FR_GIT}#subdirectory=packages/{p}' " for p in RUNNER_PACKAGES)
    + f"'{_SUPER_FR_GIT}#subdirectory=packages/fr'"
)


def env_file_path(repo_root: Path, profile: str) -> Path:
    """The host secrets file for *profile*, named after the repo (its main checkout),
    never a linked worktree's folder (gh#1243)."""
    return secrets_env_file(repo_cache_name(repo_root), profile)


def _with_git_credentials(post_create: str, backend: HostBackend, host: str | None) -> str:
    """*post_create* with git told to ask `gh` for its credentials first (gh#1991): an op
    that pushes runs git inside the ops container, and plain git over HTTPS reads no
    `GH_TOKEN`. `gh` reads the token at each push and stores none. `--force` with the
    hostname because postCreate may run with no token set yet. Never fatal, and never last:
    the fr install's status stays the command's. GitHub only: for another host fr sets no
    helper, so an op that pushes there needs its own (`docs/ops.md`)."""
    if backend != "github":
        return post_create
    name = shlex.quote(host or "github.com")
    return f"gh auth setup-git --hostname {name} --force || true; {post_create}"


OPS_TRUST_MOUNT_TARGET = "/run/fr-ops-trust"


def declared_profiles(data: object, where: Path | str) -> dict[str, Any]:
    """The `profiles:` mapping of the declarations *data* read from *where*: empty for no
    file, an empty file or an empty or missing key. Anything else is refused
    (`IsolationError`), naming *where*: a profile written into it could not be read back."""
    profiles = data.get("profiles") if isinstance(data, dict) else data
    if profiles is None:
        return {}
    if not isinstance(data, dict) or not isinstance(profiles, dict):
        what = "the file" if not isinstance(data, dict) else "`profiles:`"
        raise IsolationError(
            f"{where}: {what} is a {type(profiles).__name__}, not a mapping of profile names: "
            "fix it, then re-run. Nothing was written"
        )
    return profiles


def _read_profiles(declarations: Path) -> dict[str, Any]:
    try:
        text = declarations.read_text(encoding="utf-8") if declarations.is_file() else ""
        data = yaml.safe_load(text) if text else None
    except (OSError, ValueError, yaml.YAMLError) as err:
        raise IsolationError(
            f"{declarations} cannot be read as YAML ({err}): fix it, then re-run. Nothing was "
            "written"
        ) from err
    return declared_profiles(data, declarations)


def _resolve_ops(profiles: dict[str, Any], profile: str, ops: bool | None) -> bool | None:
    """`--ops` / `--no-ops` as given; unset keeps an existing ops profile an ops profile
    (re-scaffolding must not silently drop FR_PROFILE and the trust mount)."""
    if ops is not None:
        return ops
    entry = profiles.get(profile)
    if isinstance(entry, dict) and entry.get("ops") is True:
        print(
            f"fr init scaffold: profile {profile!r} is an ops profile; keeping it one "
            "(pass --no-ops to remove)",
            file=sys.stderr,
        )
        return True
    return None


def _trust_source() -> str:
    """The trust store's host path as devcontainer variable syntax, never a literal host
    path (the file is committed, and a literal carries the operator's username)."""
    if os.environ.get("FR_OPS_TRUST_DIR"):
        return "${localEnv:FR_OPS_TRUST_DIR}"
    if os.environ.get("XDG_STATE_HOME"):
        return "${localEnv:XDG_STATE_HOME}/fr/ops-trust"
    return "${localEnv:HOME}/.local/state/fr/ops-trust"


def _add_ops(config: dict[str, Any], profile: str, backend: HostBackend, host: str | None) -> None:
    """The ops profile's container config (R6, R19): git's credentials for an op that
    pushes, `FR_PROFILE`, and the operator's ops-trust store mounted READ-ONLY with
    `FR_OPS_TRUST_DIR` pointing at it, so a probe there sees the grants and can never write
    one. The bind mount needs its host dir (`trust_dir()`) to exist."""
    config["postCreateCommand"] = _with_git_credentials(config["postCreateCommand"], backend, host)
    env = dict(config.get("containerEnv") or {})
    env["FR_PROFILE"] = profile
    env["FR_OPS_TRUST_DIR"] = OPS_TRUST_MOUNT_TARGET
    config["containerEnv"] = env
    mounts = list(config.get("mounts") or [])
    mounts.append(f"source={_trust_source()},target={OPS_TRUST_MOUNT_TARGET},type=bind,readonly")
    config["mounts"] = mounts


def scaffold_profile(
    repo_root: Path,
    profile: str,
    purpose: str,
    tools: list[str],
    secrets: list[str],
    default: bool = False,
    force: bool = False,
    commit: bool = True,
    backend: HostBackend | None = None,
    host: str | None = None,
    features: list[str] | None = None,
    ci: str = "auto",
    tracking: str = "auto",
    ops: bool | None = None,
) -> Path:
    """Write the profile and (by default) commit it. Returns the devcontainer.json path.

    The profile must be committed for `fr isolation up` to see it — the
    worktree is cut from the branch's committed tree (super-fr#299 part 2). So
    scaffold commits by default; `commit=False` writes the files only.

    `backend`/`host` are repo-level (not per-profile — a repo lives on one
    host regardless of which devcontainer profile is active); they set the
    `forge:` service of the profile declarations, beside `ci:` and
    `tracking:` (`ci`/`tracking` take a type or `auto`, spec
    2026-09-28-fr-profiles-services §3.C). An existing version-1 file is
    migrated first, in process. With no `backend`/`host` the forge is declared
    only when the origin is a recognised one, and the CLI-install feature is
    GitHub's, as before.

    Under quiet and stealth it writes nothing and raises, whether or not the
    configuration branch holds the declarations yet: fr reads them only there,
    where a change is a reviewed pull request that scaffold does not open
    (gh#2147). Under quiet the refusal carries both files, ready to commit.
    """
    from fr.artifacts.registry import ArtifactError
    from fr.config.space import PROFILES, config_space
    from fr.placement.stealth import refuse_repo_config
    from fr.settings import SettingsError

    if not (repo_root / ".git").exists():
        raise IsolationError(
            f"{repo_root} is not a git repo — fr init scaffold only runs inside one."
        )

    if profile in RESERVED_PROFILES:
        raise IsolationError(
            f"profile name {profile!r} is reserved — fr infers a workspace's mode from "
            "its recorded profile when the state predates `target` (host → host-worktree, "
            "external → external), so a devcontainer profile by that name would be "
            "misrouted. Pick another name."
        )
    try:
        refuse_repo_config(
            repo_root, "fr init scaffold", "a devcontainer profile (and a forge label)"
        )
    except SettingsError as err:
        raise IsolationError(str(err)) from err

    config_path = repo_root / ".devcontainer" / profile / "devcontainer.json"

    def compose(
        declarations: Path, at: int, force: bool
    ) -> tuple[dict[str, Any], dict[str, dict[str, str]], bool | None]:
        return _compose(
            repo_root, declarations, at, profile, purpose, tools, force=force, backend=backend,
            host=host, features=features, ci=ci, tracking=tracking, ops=ops,
        )  # fmt: skip

    space = config_space(repo_root)
    if space.ref is not None:
        text = _branch_declarations(repo_root, space)
        with tempfile.TemporaryDirectory() as tmp:
            draft = Path(tmp) / PROFILES
            if text is not None:
                draft.write_text(text)
            at = _profiles_version()
            try:  # `force`: nothing is overwritten, so an existing config is no refusal
                config, services, ops = compose(draft, at, True)
            except (IsolationError, ArtifactError) as err:
                source = f"{space.ref}:{space.tree_path(PROFILES)}"
                raise IsolationError(str(err).replace(str(draft), source)) from err
            _update_profiles_yaml(draft, at, profile, purpose, secrets, default, services, ops=ops)
            declared = draft.read_text()
        raise IsolationError(_proposal(repo_root, space, profile, declared, config, secrets, ops))

    declarations, at = profiles_target(repo_root)
    config, services, ops = compose(declarations, at, force)
    if ops is True:
        from fr.ops.trust import trust_dir

        trust_dir().mkdir(parents=True, exist_ok=True)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(_config_text(config))

    _update_profiles_yaml(declarations, at, profile, purpose, secrets, default, services, ops=ops)
    _ensure_env_placeholders(
        env_file_path(repo_root, profile), repo_cache_name(repo_root), profile, secrets
    )
    include_validator_wrapper = False
    if plans_dir_exists(repo_root):
        try:
            ensure_validator_wrapper(repo_root)
        except ValidatorWrapperError as err:
            raise IsolationError(str(err)) from err
        include_validator_wrapper = True
    # The agents step (spec 2026-10-07-cloud-triage R19): every fr-enabled repo
    # carries the two agents fr-goal dispatches, so a cloud session finds them.
    from fr.agents import write_agents

    write_agents(repo_root)
    if commit:
        _commit_profile(repo_root, profile, include_validator_wrapper=include_validator_wrapper)
    return config_path


def _branch_declarations(repo_root: Path, space: ConfigSpace) -> str | None:
    """The declarations at the configuration branch's tip, fetched now: the operator is told
    to make the file read what scaffold prints, so a stale tip would drop a merged profile.
    Refused while the branch's file is no declarations mapping, and while the branch has
    none and the product still holds a file whose profiles the printed one would drop."""
    from fr.config.migrate import writer_for
    from fr.config.space import LEGACY_PROFILES, PROFILES, SPACE_DIR
    from fr.settings import SettingsError

    at = space.tree_path(PROFILES)
    unusable = IsolationError(
        f"{space.ref}:{at} is not UTF-8 YAML holding a `profiles:` mapping: fix it by a pull "
        "request, then re-run. Nothing was written"
    )
    try:
        writer_for(repo_root).fetch()
        text = space.at_default(PROFILES)
        data = {} if text is None else yaml.safe_load(text) or {}
    except SettingsError as err:
        raise IsolationError(f"{err}. Nothing was written") from err
    except (ValueError, yaml.YAMLError) as err:  # not UTF-8, an impossible date, bad YAML
        raise unusable from err
    try:
        declared_profiles(data, at)
    except IsolationError as err:
        raise unusable from err
    if text is not None:
        return text
    branch = str(space.ref).removeprefix("origin/")
    for rel, remedy in (
        (LEGACY_PROFILES, "Move them first with `fr migrate artifacts --yes`"),
        (f"{SPACE_DIR}/{PROFILES}", f"Propose that file as {at} on {branch} first"),
    ):
        held = repo_root / rel
        if held.exists() or held.is_symlink():
            raise IsolationError(
                f"{held} holds profile declarations fr ignores under {space.placement}, and "
                f"{space.ref} has no {at}. {remedy}, merge the pull request, then re-run. "
                "Nothing was written"
            )
    return None


def _config_text(config: dict[str, Any]) -> str:
    return json.dumps(config, indent=2, ensure_ascii=False) + "\n"


def _proposal(
    repo_root: Path,
    space: ConfigSpace,
    profile: str,
    declared: str,
    config: dict[str, Any],
    secrets: list[str],
    ops: bool | None,
) -> str:
    """The quiet refusal: what scaffold would have written, and where each file goes."""
    assert space.ref is not None
    branch = space.ref.removeprefix("origin/")
    lines = [
        f"placement {space.placement}: the profile declarations live on the configuration "
        f"branch {branch}, where fr init scaffold does not propose a change. Nothing was "
        "written. To add the profile:",
        "",
        f"1. Open a pull request into {branch} that makes {space.tree_path('profiles.yaml')} read:",
        "",
        declared,
        f"2. Commit .devcontainer/{profile}/devcontainer.json to the product with:",
        "",
        _config_text(config),
    ]
    if secrets:
        lines.append(
            f"3. Put the secret values in {env_file_path(repo_root, profile)} on this host, "
            "never in the repo."
        )
    if ops is True:
        from fr.ops.trust import trust_dir

        lines.append(f"The ops profile mounts your trust store: mkdir -p {trust_dir()}")
    return "\n".join(lines).rstrip()


def _compose(
    repo_root: Path,
    declarations: Path,
    at: int,
    profile: str,
    purpose: str,
    tools: list[str],
    *,
    force: bool,
    backend: HostBackend | None,
    host: str | None,
    features: list[str] | None,
    ci: str,
    tracking: str,
    ops: bool | None,
) -> tuple[dict[str, Any], dict[str, dict[str, str]], bool | None]:
    """The devcontainer config, the services and the settled `ops` of *profile*, given the
    *declarations* file at version *at*. Every refusal over the inputs is raised here,
    before the caller's first write."""
    feature_backend: HostBackend = backend or "github"
    # Before ANY write (gh#574): an unknown tool, or declarations whose `profiles:` is no
    # mapping, must leave no file behind.
    ops = _resolve_ops(_read_profiles(declarations), profile, ops)
    resolved = resolve_tools(tools, list(features or []))
    tool_names = {parse_tool(t)[0] for t in tools}

    config_path = repo_root / ".devcontainer" / profile / "devcontainer.json"
    if config_path.exists() and not force:
        raise IsolationError(
            f"{config_path} already exists — re-run with --force to overwrite "
            "(the host secrets file is preserved either way)."
        )

    # Services (and the v1 -> v2 migration) settle before the first write too: an
    # inconclusive `auto` refuses naming its flag and leaves the tree as found.
    services = _prepare_profiles(repo_root, declarations, at, backend, host, ci, tracking)

    # Gated on the TOOLS, not the feature ref: a bare `--feature <java ref>` is
    # taken exactly as written (p4r-f4).
    java_opts = resolved.get(JAVA_FEATURE)
    if tool_names & {"java", "maven"} and java_opts is not None and "version" not in java_opts:
        _apply_detected_java_version(repo_root, java_opts)

    # uv is infrastructure for the required fr install below, not an optional
    # project tool. Every generated profile must provide it.
    feature_map: dict[str, dict[str, object]] = {KNOWN_TOOLS["uv"].feature: {}}
    host_feature = HOST_CLI_FEATURE.get(feature_backend)
    if host_feature:
        feature_map[host_feature] = {}
    feature_map.update(resolved)

    post_create = POST_CREATE
    host_pin = HOST_CLI_PINS.get(feature_backend)
    if host_pin is not None:
        post_create = f"{POST_CREATE} && {render_host_cli_post_create(host_pin)}"

    repo_name = repo_cache_name(repo_root)  # the repo, not a worktree's folder (gh#1243)
    config: dict[str, Any] = {
        "name": f"{repo_name} — {profile}",
        "image": BASE_IMAGE,
        "features": feature_map,
        "postCreateCommand": post_create,
        # Mount the workspace at its HOST path (not /workspaces/<name>):
        # linked-worktree gitdir back-pointers record host abspaths, so git
        # only works in-container when worktree + base .git share the host
        # layout. Pairs with the base-.git mount that `fr isolation up` adds.
        "workspaceMount": "source=${localWorkspaceFolder},target=${localWorkspaceFolder},type=bind",
        "workspaceFolder": "${localWorkspaceFolder}",
        "runArgs": [
            "--env-file",
            f"${{localEnv:HOME}}/.config/fr/secrets/{repo_name}/{profile}.env",
        ],
        "customizations": {"fr": {"profile": profile, "purpose": purpose}},
    }
    if "uv" in tool_names:
        # `containerEnv`, not `remoteEnv`: it is set on the container itself, so
        # EVERY process in it sees it — `devcontainer exec` (what `fr isolation
        # exec` runs), the postCreateCommand, and a raw `docker exec` alike.
        # `remoteEnv` reaches only what the devcontainer CLI launches. Absent
        # rather than empty for every other profile.
        config["containerEnv"] = {"UV_PROJECT_ENVIRONMENT": UV_CONTAINER_PROJECT_ENV}
    if ops is True:
        forge = services.get("forge") or {}
        _add_ops(config, profile, feature_backend, host or forge.get("host"))
    return config, services, ops


def _apply_detected_java_version(repo_root: Path, java_opts: dict[str, object]) -> None:
    """Pin the java feature to the project's detected major, reporting where it
    came from — or warn that the feature's default will be used (spec §3.A)."""
    detected = detect_java_version(repo_root)
    if detected is None:
        print(
            "java version not detected — the java feature's default (latest) will be "
            "used; pass --tool java@<major> to pin it",
            file=sys.stderr,
        )
        return
    major, source = detected
    java_opts["version"] = major
    print(f"java {major} (from {source})", file=sys.stderr)


def _commit_profile(
    repo_root: Path, profile: str, *, include_validator_wrapper: bool = False
) -> None:
    """Scoped commit of just the profile files on the current branch (HEAD).

    Stages only what scaffold wrote — `.devcontainer/<profile>/` and
    `.devcontainer/fr-profiles.yaml` — so the operator's other working-tree
    changes are never swept in. The host secrets env-file lives outside the
    repo and is never committed. No-ops cleanly when nothing is staged: a
    git-ignored `.devcontainer` warns; an unchanged re-scaffold is silent.
    """
    from fr.agents import AGENT_NAMES, AGENTS_DIR

    declaration = profiles_target(repo_root)[0].relative_to(repo_root).as_posix()
    paths = [f".devcontainer/{profile}", declaration]
    if include_validator_wrapper:
        paths.append("scripts/validate-plans.sh")
    # The agents ride along unless the repo ignores them: one ignored path makes
    # `git add` refuse every path it was given, and the commit's pathspec with it.
    paths += [
        rel
        for rel in (str(AGENTS_DIR / f"{name}.md") for name in AGENT_NAMES)
        if (repo_root / rel).exists() and not is_ignored(repo_root, rel)
    ]
    if is_ignored(repo_root, f".devcontainer/{profile}"):
        print(
            f"warning: .devcontainer is git-ignored — profile {profile!r} written "
            "but not committed; `fr isolation up` won't see it.",
            file=sys.stderr,
        )
        return
    _git(repo_root, "add", "--", *paths)
    # `git diff --cached --quiet` → rc 0 means nothing staged (unchanged).
    if _git(repo_root, "diff", "--cached", "--quiet", "--", *paths).returncode == 0:
        return
    # Pathspec on `commit` records ONLY these paths — any other staged changes
    # the operator had stay staged, never swept into the scaffold commit.
    result = _git(
        repo_root,
        "commit",
        "-m",
        fr_message(repo_root, f"chore(fr): scaffold {profile} devcontainer profile"),
        "--",
        *paths,
    )
    if result.returncode != 0:
        # Don't leave the profile half-staged on failure (e.g. no git identity).
        _git(repo_root, "reset", "-q", "--", *paths)
        raise IsolationError(f"git commit failed: {result.stderr.strip() or result.stdout.strip()}")


def quiet_leaves_uncommitted(repo_root: Path, paths: list[str]) -> bool:
    """Under quiet, fr makes no commit on a product branch (R23), and repo configuration
    (`.claude/agents`) is written there for the OPERATOR to commit. Says so on stderr and
    returns True; False (commit as usual) otherwise."""
    from fr.artifacts.paths import outside_repo

    placement = outside_repo(repo_root)
    if placement is None:
        return False
    print(
        f"fr: placement {placement}: wrote {', '.join(paths)} (repo configuration) but made no "
        "commit: fr never commits on a product branch under quiet or stealth (R23, R24); "
        "commit them "
        "yourself",
        file=sys.stderr,
    )
    return True


def commit_paths(repo_root: Path, paths: list[str], message: str) -> bool:
    """Stage and commit exactly `paths` (pathspec commit: other staged work stays
    staged); whether a commit was made. Raises `IsolationError` when git refuses."""
    if quiet_leaves_uncommitted(repo_root, paths):
        return False
    _git(repo_root, "add", "--", *paths)
    if _git(repo_root, "diff", "--cached", "--quiet", "--", *paths).returncode == 0:
        return False
    result = _git(repo_root, "commit", "-m", fr_message(repo_root, message), "--", *paths)
    if result.returncode != 0:
        _git(repo_root, "reset", "-q", "--", *paths)
        raise IsolationError(f"git commit failed: {result.stderr.strip() or result.stdout.strip()}")
    return True


def _git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo_root), *args], capture_output=True, text=True)


def _profiles_version() -> int:
    from fr.artifacts.registry import artifact_kind

    return artifact_kind("profiles").current_version


def profiles_target(repo_root: Path) -> tuple[Path, int]:
    """Where scaffold writes the profile declarations, and at which version, under the
    `repo` placement (it writes nothing under the others): `.fr/profiles.yaml` at the
    current version (spec 2026-11-19-event-driven-a-la-carte R9), or the old
    `.devcontainer/fr-profiles.yaml`, kept at version 2, while only that one exists (R13:
    `fr migrate artifacts --yes` moves it). A link on the way there is refused."""
    from fr.config.space import LEGACY_PROFILES, link_problem
    from fr.isolation.types import profiles_path

    path = profiles_path(repo_root)
    problem = link_problem(repo_root, path)
    if problem is not None:
        raise IsolationError(f"{problem}: fr never writes through a link. Nothing was written")
    legacy = path == Path(repo_root) / LEGACY_PROFILES
    return path, 2 if legacy else _profiles_version()


def _prepare_profiles(
    repo_root: Path,
    path: Path,
    at: int,
    backend: str | None,
    host: str | None,
    ci: str,
    tracking: str,
) -> dict[str, dict[str, str]]:
    """Bring the declarations at *path* to version 2 (the SAME 1 -> 2 migration
    function the CLI-entry gate runs — `init` is exempt from that gate, spec
    §3.E.1) and settle the service blocks to write. A refusal at either step
    leaves the file byte-identical: an unmigratable v1 file is untouched by the
    migration itself, and a migrated one is restored if `auto` is inconclusive."""
    from fr.artifacts.profiles_services import rewrite_to_services
    from fr.artifacts.registry import artifact_kind
    from fr.artifacts.runner import ArtifactMigrationError
    from fr.services.init import resolve_init_services
    from fr.services.model import ServicesError

    kind = artifact_kind("profiles")
    original: bytes | None = path.read_bytes() if path.is_file() else None
    migrated = False
    try:
        if original is not None:
            version = kind.read_version(path)
            if version > at:
                raise IsolationError(
                    f"{path} is on version {version}, newer than this fr writes "
                    f"({kind.current_version}) — upgrade fr."
                )
            if version < 2:
                rewrite_to_services(path)
                kind.write_version(path, 2)
                migrated = True
        existing = (yaml.safe_load(path.read_text()) if path.is_file() else None) or {}
        if migrated:
            # What the migration just derived is not the operator's declaration:
            # `auto` detects those again (and asks, when it cannot).
            existing.pop("ci", None)
            existing.pop("tracking", None)
        return resolve_init_services(
            repo_root, existing, backend=backend, host=host, ci=ci, tracking=tracking
        )
    except BaseException as err:
        # ANY failure leaves the file as found — an unexpected one included.
        if original is not None and path.read_bytes() != original:
            path.write_bytes(original)
        if isinstance(err, ArtifactMigrationError | ServicesError):
            raise IsolationError(str(err)) from err
        raise


def _update_profiles_yaml(
    path: Path,
    at: int,
    profile: str,
    purpose: str,
    secrets: list[str],
    default: bool,
    services: dict[str, dict[str, str]],
    ops: bool | None = None,
) -> None:
    from fr.artifacts.registry import artifact_kind, read_verbatim
    from fr.services.render import SERVICE_ORDER, render_services

    # Verbatim: `read_text` would turn CRLF into LF before the surgery saw it.
    bom, text = read_verbatim(path) if path.is_file() else ("", "")
    data = (yaml.safe_load(text) if text else {}) or {}
    data["profiles"] = declared_profiles(data, path)
    # Merge, never replace: keys this scaffold does not own survive a re-scaffold.
    existing = data["profiles"].get(profile)
    entry: dict[str, object] = dict(existing) if isinstance(existing, dict) else {}
    entry.update({"purpose": purpose, "secrets": secrets})
    if ops is True:
        entry["ops"] = True
    elif ops is False:
        entry.pop("ops", None)
    data["profiles"][profile] = entry
    if default or "default" not in data:
        data["default"] = profile if default else data.get("default", profile)
    # The stamp is re-applied below; the service blocks are rendered as text
    # (the one renderer the migration also uses), never round-tripped.
    dropped = ("schema_version", "backend", "host", *SERVICE_ORDER)
    for key in dropped:
        data.pop(key, None)
    path.parent.mkdir(parents=True, exist_ok=True)
    edited = _edit_profiles_text(text, profile, entry, data["default"], dropped[1:], data)
    if edited is None:
        # No file yet, or a layout line surgery cannot handle: the whole-file
        # dump, which says the right thing but drops the operator's comments.
        edited = yaml.safe_dump(data, sort_keys=False)
    newline = "\r\n" if "\r\n" in text else "\n"
    if newline != "\n":
        edited = edited.replace("\r\n", "\n").replace("\n", newline)
    path.write_text(bom + edited + render_services(services, newline=newline), newline="")
    artifact_kind("profiles").write_version(path, at)


_TOP_LEVEL_KEY_RE = re.compile(r"^([A-Za-z_][\w-]*)[ \t]*:")


def _edit_profiles_text(
    text: str,
    profile: str,
    entry: dict[str, object],
    default: str,
    drop: tuple[str, ...],
    expected: dict[str, object],
) -> str | None:
    """`text` with `profile`'s entry under `profiles:` replaced or appended,
    `default:` set, and the top-level `drop` keys removed — every other line,
    comments included, kept byte-for-byte (super-fr#805). `None` when there is
    no text or the result does not parse back to `expected` (a flow-style
    `profiles: {...}`, an anchor...): the caller then dumps the whole file."""
    if not text.strip():
        return None
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = _drop_top_level_keys(text.split("\n"), drop)
    if lines and lines[-1] == "":
        lines.pop()  # the final newline is re-added below

    def top(i: int) -> str | None:
        m = _TOP_LEVEL_KEY_RE.match(lines[i])
        return m.group(1) if m else None

    starts = [i for i in range(len(lines)) if top(i) == "profiles"]
    if len(starts) != 1:
        return None  # absent or duplicated
    try:
        if yaml.safe_load(lines[starts[0]].split(":", 1)[1] or "") is not None:
            return None  # `profiles: {...}` on one line
    except yaml.YAMLError:
        return None  # `profiles: {` going on below, a tag
    head = starts[0]
    end = head + 1  # the block: indented, blank or indented-comment lines
    while end < len(lines) and (not lines[end].strip() or lines[end][:1] in (" ", "\t")):
        end += 1
    while end > head + 1 and not lines[end - 1].strip():
        end -= 1

    def indent(line: str) -> int:
        return len(line) - len(line.lstrip(" \t"))

    def is_key(line: str) -> bool:
        return bool(line.strip()) and not line.lstrip().startswith("#")

    keys = [i for i in range(head + 1, end) if is_key(lines[i])]
    child = min((indent(lines[i]) for i in keys), default=2)
    rendered = [
        " " * child + ln
        for ln in yaml.safe_dump({profile: entry}, sort_keys=False).rstrip("\n").split("\n")
    ]
    entry_re = re.compile(rf"^[ \t]{{{child}}}{re.escape(profile)}[ \t]*:")
    at = next((i for i in keys if entry_re.match(lines[i])), None)
    if at is None:
        lines[end:end] = rendered
    else:
        # The entry runs to the next line at or above its indent — a sibling,
        # or a comment that heads the sibling — less its trailing blank lines.
        stop = at + 1
        while stop < end and (not lines[stop].strip() or indent(lines[stop]) > child):
            stop += 1
        while stop > at + 1 and not lines[stop - 1].strip():
            stop -= 1
        lines[at:stop] = rendered

    default_line = yaml.safe_dump({"default": default}, sort_keys=False).rstrip("\n")
    at_default = next((i for i in range(len(lines)) if top(i) == "default"), None)
    if at_default is None:
        lines.append(default_line)
    else:
        lines[at_default] = default_line

    # Split on `\n` alone (never `splitlines`, which also breaks on `\x0c` and
    # U+2028 inside a comment); a kept `\r` is stripped here and re-added.
    out = newline.join(ln.rstrip("\r") for ln in lines) + newline
    # The strict loader refuses a duplicate key: `safe_load` keeps the last,
    # so an appended `dev:` beside an unmatched `"dev":` would read as intended.
    from fr.yamlio import StrictLoader

    try:
        reread = yaml.load(out, Loader=StrictLoader) or {}  # noqa: S506
    except yaml.YAMLError:
        return None
    reread.pop("schema_version", None)
    return out if reread == expected else None


def _drop_top_level_keys(lines: list[str], keys: tuple[str, ...]) -> list[str]:
    """`lines` without the top-level `keys` and their indented continuation."""
    kept: list[str] = []
    dropping = False
    for line in lines:
        m = _TOP_LEVEL_KEY_RE.match(line)
        if m:
            dropping = m.group(1) in keys
        elif line[:1] not in (" ", "\t") and line.strip():
            dropping = False  # a top-level comment ends the block
        if not dropping:
            kept.append(line)
    return kept


def _ensure_env_placeholders(env_file: Path, repo: str, profile: str, secrets: list[str]) -> None:
    env_file.parent.mkdir(parents=True, exist_ok=True)
    existing = env_file.read_text() if env_file.is_file() else ""
    lines = [] if existing else [f"# fr isolation secrets — {repo}/{profile}", ""]
    present = {
        ln.lstrip("# ").split("=", 1)[0].strip() for ln in existing.splitlines() if "=" in ln
    }
    for key in secrets:
        if key in present:  # set or placeholder already present — never touch
            continue
        lines.append(f"# {key}=")
    if lines or not existing:
        env_file.write_text(
            existing + ("\n" if existing and lines else "") + "\n".join(lines) + "\n"
        )
    harden_secret_file(env_file)  # 0600 file / 0700 dirs — never a world-readable store
