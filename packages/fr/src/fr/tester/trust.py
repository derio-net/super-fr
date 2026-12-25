"""The probe trust grant (spec 2026-11-29-tester-gate-walker R21).

A probe is repo-authored code the operator's walker runs on the host. Before the first one
of a walk runs, the operator is shown every probe command and the files they name, and
grants trust over that exact set AND the committed code tree: the same fingerprint
(`fr.ops.trust`'s file hashing, `CODE_KEY`) and the same refusal of uncommitted paths as
`fr ops trust` for ops. The grant lives outside every repo, under its own root
(`FR_TESTER_TRUST_DIR`), so an ops grant never grants a probe and the reverse. A probe set
that changed since its grant is shown as the change and asked again; a declined or refused
grant means no probe runs and the steps are walked without them.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from fr.ops import trust as ops_trust
from fr.tester.probes_model import Probe

TRUST_DIR_ENV = "FR_TESTER_TRUST_DIR"


def trust_dir() -> Path:
    """`$FR_TESTER_TRUST_DIR`, else `$XDG_STATE_HOME/fr/tester-trust`, else
    `~/.local/state/fr/tester-trust`: never under `fr.ops.trust.trust_dir()`."""
    override = os.environ.get(TRUST_DIR_ENV)
    if override:
        return Path(override)
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(state) / "fr" / "tester-trust"


def store_path(repo_root: Path, plan_slug: str) -> Path:
    return trust_dir() / ops_trust.repo_key(repo_root) / f"{plan_slug}.json"


def _texts(probes: Sequence[Probe]) -> list[str]:
    return [c for p in probes for c in (p.run, p.snapshot, p.compare) if c is not None]


def fingerprint(probes: Sequence[Probe], workdir: Path, *, code_tree: str) -> dict[str, str]:
    """`{probe:<id>: hash, file:<path>: hash, code:tree: digest}`, sorted: each probe, the
    files its commands name, and the committed code tree's digest."""
    out = {
        f"probe:{p.id}": hashlib.sha256(
            json.dumps(p.model_dump(mode="json"), sort_keys=True).encode()
        ).hexdigest()
        for p in probes
    }
    out[ops_trust.CODE_KEY] = code_tree
    for rel in ops_trust.referenced_files(_texts(probes), workdir):
        content = (workdir / rel).read_bytes()
        key = f"{ops_trust.FILE_PREFIX}{rel}"
        out[key] = hashlib.sha256(rel.encode() + b"\0" + content).hexdigest()
    return dict(sorted(out.items()))


def read_grant(repo_root: Path, plan_slug: str) -> tuple[ops_trust.Trusted | None, str | None]:
    """`(grant, why)`: the operator's grant for this plan's probes, from the store, never
    from a repo; *why* says a stored grant file exists but cannot be read (it then grants
    nothing, and the operator is told rather than silently asked again)."""
    path = store_path(repo_root, plan_slug)
    try:
        text = path.read_text()
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, f"your stored probe grant {path} cannot be read ({exc})"
    try:
        data = json.loads(text)
        return ops_trust.Trusted(
            sha256=str(data["sha256"]),
            ops=dict(data["ops"]),
            granted=str(data["granted"]),
            tree=dict(data.get("tree") or {}),
        ), None
    except (ValueError, KeyError, TypeError) as exc:
        return None, f"your stored probe grant {path} cannot be read ({exc!r})"


def load_grant(repo_root: Path, plan_slug: str) -> ops_trust.Trusted | None:
    """The operator's grant for this plan's probes, or None (none stored, or unreadable)."""
    return read_grant(repo_root, plan_slug)[0]


def store_grant(
    repo_root: Path, plan_slug: str, fp: Mapping[str, str], tree: Mapping[str, str]
) -> None:
    from fr.journal.model import journal_now

    record = {
        "sha256": ops_trust.set_hash(fp),
        "ops": dict(sorted(fp.items())),
        "granted": journal_now(),
        "tree": dict(sorted(tree.items())),
    }
    ops_trust._write_private(store_path(repo_root, plan_slug), json.dumps(record, indent=2) + "\n")


def _unreadable(exc: OSError) -> str:
    return str(exc.filename or exc)


def describe(probes: Sequence[Probe], workdir: Path) -> list[str]:
    """Every probe command, its timeout and the files the fingerprint hashes, control
    characters stripped (the model refuses them; this is the second guard)."""
    from fr.ops.mask import strip_control

    return [strip_control(line) for line in _describe(probes, workdir)]


def _describe(probes: Sequence[Probe], workdir: Path) -> list[str]:
    lines: list[str] = []
    for p in probes:
        flags = (["since"] if p.since else []) + ([f"timeout {p.timeout:g} s"] if p.timeout else [])
        lines.append(f"  probe {p.id}" + (f"  ({', '.join(flags)})" if flags else ""))
        for name in ("run", "snapshot", "compare"):
            if (value := getattr(p, name)) is not None:
                lines.append(f"    {name}: {value}")
    files = ops_trust.referenced_files(_texts(probes), workdir)
    lines.append("  files: " + (", ".join(files) if files else "(none)"))
    return lines


def ensure_grant(
    workdir: Path,
    repo_root: Path,
    plan_slug: str,
    probes: Sequence[Probe],
    *,
    say: Callable[[str], None],
    confirm: Callable[[str], bool],
) -> bool:
    """Whether the probes may run. A standing grant over this exact set and code tree
    allows them silently; else the set is shown (with what changed when an earlier grant
    exists) and the operator is asked. Uncommitted paths refuse the grant outright (the
    probes could run code the fingerprint does not cover), and so does a tree git cannot
    read; a declined grant means no probe runs."""
    from fr.git import GitUnavailableError

    try:
        dirty = ops_trust.dirty_paths(workdir)
        tree = ops_trust.head_tree(workdir)
    except GitUnavailableError as exc:
        say(f"  probes do not run: git cannot read the workspace ({exc})")
        return False
    if dirty:
        say(
            "  probes do not run: the workspace has uncommitted paths, "
            f"so no grant can cover them: {ops_trust.shown_paths(dirty)}"
        )
        return False
    try:
        fp = fingerprint(probes, workdir, code_tree=ops_trust.tree_digest(tree))
    except OSError as exc:
        say(f"  probes do not run: {_unreadable(exc)} unreadable")
        return False
    except ops_trust.EscapingLinkError as exc:
        say(f"  probes do not run: {exc}")
        return False
    granted, unreadable = read_grant(repo_root, plan_slug)
    if granted is not None and granted.sha256 == ops_trust.set_hash(fp):
        return True
    if unreadable:
        say(f"  {unreadable}; asking again")
    say("  the probes of this walk run code from the repository on your machine:")
    for line in describe(probes, workdir):
        say(line)
    if granted is not None:
        say("  changed since your last grant:")
        for line in ops_trust.diff(fp, granted).lines():
            say(f"    {line}")
        moved = ops_trust.tree_changes(granted.tree, tree)
        if moved:
            say(f"    committed files changed: {ops_trust.shown_paths(moved[:20])}"
                + (" ..." if len(moved) > 20 else ""))  # fmt: skip
    if not confirm("Trust these probes and the committed code tree, and run them?"):
        say("  not trusted: the steps are walked without probes")
        return False
    store_grant(repo_root, plan_slug, fp, tree)
    return True


def grant_problem(
    workdir: Path, repo_root: Path, plan_slug: str, probes: Sequence[Probe]
) -> str | None:
    """Why the standing grant no longer covers *probes* and the workspace as it is NOW, or
    None while it does: no uncommitted path, and the fingerprint (probe texts, named files,
    committed code tree) equals the stored grant's. Asks nothing; any doubt (git unreadable,
    no grant, an unreadable grant file) is a reason. Called immediately before every probe
    run, so a tree that moved since the grant (a refresh, a merge, an edit during a retry)
    never runs code nobody granted."""
    from fr.git import GitUnavailableError

    try:
        dirty = ops_trust.dirty_paths(workdir)
        if dirty:
            names = ops_trust.shown_paths(dirty)
            return f"the workspace has uncommitted paths since the grant: {names}"
        tree = ops_trust.head_tree(workdir)
    except GitUnavailableError as exc:
        return f"git cannot read the workspace ({exc})"
    granted, unreadable = read_grant(repo_root, plan_slug)
    if granted is None:
        return unreadable or "no probe grant is stored"
    try:
        fp = fingerprint(probes, workdir, code_tree=ops_trust.tree_digest(tree))
    except OSError as exc:
        return f"{_unreadable(exc)} unreadable"
    except ops_trust.EscapingLinkError as exc:
        return str(exc)
    if granted.sha256 == ops_trust.set_hash(fp):
        return None
    if fp.get(ops_trust.CODE_KEY) != granted.ops.get(ops_trust.CODE_KEY):
        return "the committed code tree changed since the grant"
    return "the probe set or a file it names changed since the grant"


def still_granted(workdir: Path, repo_root: Path, plan_slug: str, probes: Sequence[Probe]) -> bool:
    """Whether `grant_problem` finds none."""
    return grant_problem(workdir, repo_root, plan_slug, probes) is None
