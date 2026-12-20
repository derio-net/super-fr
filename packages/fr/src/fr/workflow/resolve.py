"""Workflow shape resolution — repo > shipped (spec §4.A, Phase 6).

Mirrors `fr.models`' repo-over-user precedent:

    .fr/workflows/<name>.yaml                          # repo override / repo-authored
    plugins/super-fr/defaults/workflows/<name>.yaml    # shipped

`fr-goal` with no argument resolves `fr-goal`; `fr-goal ux-research`
resolves that name through the same order. Override is WHOLESALE — a repo
file of a given name is used exactly as parsed, never merged field-by-field
or step-by-step with the shipped manifest of the same name.

**Where "shipped" lives at runtime.** Shipped manifests travel with the super-fr
plugin's own defaults tree (`plugins/super-fr/defaults/workflows/`, spec
2026-11-19-event-driven-a-la-carte R15; CI tripwire
`tests/unit/test_tripwire_shipped_defaults.py`) and are not something a consumer
repo's checkout contains. The walk is `fr._shipped`'s, one for every kind:

1. `.fr/workflows/<name>.yaml` in the repo's configuration space — the repo's own
   override, which wins wholesale (under quiet/stealth only from the protected
   branch's reviewed tip, else the shipped shape is used: `fr.config.degraded`);
2. `$FR_SHIPPED_DEFAULTS_DIR/workflows/<name>.yaml`, then the older
   `$FR_SHIPPED_WORKFLOWS_DIR/<name>.yaml` (R16, with a notice; before fr 9.2 only,
   refused after it) — the explicit escape, for tests and for any harness that is not
   Claude Code;
3. the copy **inside the `fr` wheel** (`fr/defaults/workflows/`,
   `packaged_shipped_workflows_dir()`) — version-matched with the running
   `fr` by construction;
4. `~/.claude/plugins/marketplaces/derio-net--super-fr/plugins/super-fr/
   defaults/workflows/<name>.yaml` — the Claude Code plugin clone.

**Step 3 exists because steps 1, 2 and 4 are all absent by default on a
non-Claude-Code host** (review r5-b5). A hermes pod gets hooks and a SOUL
block from `fr hermes install`, not a marketplace clone; an OpenCode consumer
never has one either. Verified on a clean `uv tool install` with an empty `HOME`:
`fr run start fr-goal` failed with "unknown workflow shape", and `fr workflow
check --all` reported "no workflow shapes found" *and exited 0*, so smoke step
§8.0.3 passed while nothing was installed.

**Step 3 comes BEFORE step 4** (review r5-e14). The wheel copy ships with the
`fr` that will execute the shape, so it can never disagree with the code
reading it; the marketplace clone is updated independently and an operator who
upgrades `fr` without re-running `install.sh` would otherwise keep resolving a
**stale** shape — silently, at the wrong granularity. An operator who really
does want the clone to win still has step 2, which is explicit and therefore
cannot surprise anyone.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fr import _shipped
from fr.artifacts.paths import KIND_DIRS
from fr.workflow.model import WorkflowError, WorkflowManifest, parse_manifest

if TYPE_CHECKING:
    from fr.parser import Plan

REPO_WORKFLOWS_REL = Path(KIND_DIRS["workflow"])
SHIPPED_WORKFLOWS_REL = _shipped.plugin_rel("workflows")


def repo_workflows_dir(repo_root: Path) -> Path:
    """The repo's own workflow manifests for the product checkout *repo_root*:
    `.fr/workflows/` in its configuration space, or the old `workflows/` below the old root
    while only that one exists (spec 2026-11-19-event-driven-a-la-carte R9, R13)."""
    from fr.config.space import located

    return located(Path(repo_root), "workflow")


def packaged_shipped_workflows_dir() -> Path | None:
    """The shipped manifests that travel inside the `fr` wheel, or `None`.

    The materialisation (zip-safe `as_file`, process-lifetime extraction) is
    `fr._shipped.packaged_dir`'s; `None` means "this source contributes
    nothing", never an error.
    """
    return _shipped.packaged_kind_dir("workflows")


def shipped_workflow_dirs(shipped_root: Path | None = None) -> list[Path]:
    """The shipped sources, in lookup order (see the module docstring).

    An explicit `shipped_root` replaces the variables; otherwise
    `$FR_SHIPPED_DEFAULTS_DIR/workflows` and `$FR_SHIPPED_WORKFLOWS_DIR` come first,
    then the wheel's own copy, and the marketplace clone last, so an `fr` upgrade
    cannot be shadowed by a clone nobody re-installed (`fr._shipped`).

    One list, built once, so `resolve_workflow` and `fr workflow check --all`
    cannot search different places — a discovery that finds a shape the
    resolver would not (or the reverse) is exactly how "`--all` is green but
    the run fails" happens.
    """
    return _shipped.shipped_dirs(
        "workflows",
        packaged=packaged_shipped_workflows_dir(),
        shipped_root=shipped_root,
        error=WorkflowError,
    )


def search_dirs(repo_root: Path, shipped_dir: Path | None = None) -> list[Path]:
    """Every directory `resolve_workflow` would look in, in the same order.

    Derived from `shipped_workflow_dirs` rather than restated, so discovery
    and resolution cannot disagree about where a shape lives.
    """
    return [repo_workflows_dir(repo_root), *shipped_workflow_dirs(shipped_dir)]


def discover_names(repo_root: Path, shipped_dir: Path | None = None) -> list[str]:
    """Every shape name `resolve_workflow` could resolve, sorted: the one list
    `fr workflow check --all`, `fr settings check` and the disabled refusal read."""
    names: set[str] = set()
    for d in search_dirs(repo_root, shipped_dir):
        if d.is_dir():
            names |= {p.stem for p in d.glob("*.yaml")}
    return sorted(names)


class UnknownWorkflowError(WorkflowError):
    """No definition was found, as distinct from an incompatible definition."""


def recorded_workflow(
    workflow: str, repo_root: Path, *, shipped_root: Path | None = None
) -> WorkflowManifest:
    """Resolve a cursor identity, never executing a definition copied into the cursor."""
    name, separator, version = workflow.partition("@")
    if separator and version not in {"1", "2"}:
        raise WorkflowError(f"unsupported recorded workflow schema: {workflow!r}; upgrade fr")
    shape = resolve_workflow(name, repo_root, shipped_root=shipped_root, recorded=version)
    if shape.workflow != name or (separator and version != str(shape.schema_version)):
        raise WorkflowError(
            f"run was started against {workflow!r}, but {name!r} now declares schema "
            f"{shape.schema_version} ({shape.workflow}); restore the trusted definition "
            "or explicitly rebind with `fr run reshape`."
        )
    return shape


def resolve_workflow(
    name: str, repo_root: Path, *, shipped_root: Path | None = None, recorded: str = ""
) -> WorkflowManifest:
    """Resolve shape `name`: a repo-authored manifest wins wholesale over the
    shipped one of the same name; falls back to shipped when absent.

    Raises `WorkflowError` naming EVERY searched path when none exists, so
    the operator sees exactly where to put an override — and, when the shape
    was expected to be shipped, which installation is missing it.
    """
    repo_dir = repo_workflows_dir(repo_root)
    shipped = shipped_workflow_dirs(shipped_root)
    if recorded == "1" and name in {"fr-goal", "fr-goal-light", "fr-debugging"}:
        # A reviewed repo override still wins wholesale. Neither a newer wheel nor a
        # stale marketplace supplies a replacement for a known historical release.
        from importlib.resources import files

        from fr.config.degraded import usable_bytes

        override = repo_dir / f"{name}.yaml"
        if override.is_file():
            data = usable_bytes(repo_root, override, f"run workflow shape {name!r}")
            if data is not None:
                return parse_manifest(data.decode("utf-8"))
        return parse_manifest(files("fr.workflow").joinpath("v1", f"{name}.yaml").read_text())
    candidates = _shipped.lookup_candidates(name, repo_dir, shipped)

    for path in candidates:
        if path.is_file():
            if path.parent == repo_dir:
                from fr.config.degraded import usable_bytes

                # The whole manifest is executable configuration (its `kind: cli` argv,
                # R7): under quiet and stealth, the protected branch's reviewed tip, or
                # ignored for the shipped shape while that branch is not protected.
                data = usable_bytes(repo_root, path, f"run workflow shape {name!r}")
                if data is None:
                    continue
                return parse_manifest(data.decode("utf-8"))
            return parse_manifest(path.read_text())

    searched = " and ".join(str(p) for p in candidates)
    raise UnknownWorkflowError(f"unknown workflow shape {name!r} — searched {searched}")


def workflow_for_plan(
    plan: Plan, repo_root: Path | None = None, *, shipped_root: Path | None = None
) -> WorkflowManifest:
    """The shape `plan` dispatches at (spec §4.A.1, Phase 12).

    `resolve_workflow` answers "given a name, which manifest?"; this
    answers the prior question dispatch actually asks — "given a plan on
    disk, which name?" — by reading `_meta.yaml`'s optional `workflow:`
    key and running it through the SAME repo > shipped lookup. There is
    no second search order and no second default constant.

    **No key means exactly today's behaviour**: `FR_GOAL_PHASE_DISPATCH`,
    the identical object `tick` and `fr apply --to` have always defaulted
    to, returned without touching the filesystem. That is what lets the
    live bridge keep ticking every pre-Phase-12 plan through the upgrade,
    and why a plan with no shape needs no `repo_root` at all.

    **A named shape that does not resolve raises `WorkflowError`** naming
    the plan and both searched paths — it is NEVER a fallback to the
    default. Falling back would dispatch a plan at the wrong granularity
    while reporting success, which is the failure mode this design has
    produced most often. For the same reason, a named shape with no repo
    root to search raises rather than quietly resolving only the shipped
    half of the order and calling that resolution.

    `repo_root` defaults to `plan.repo_root` — the bridge holds a `Plan`
    and no separate root, and a plan parsed inside a repo already knows
    where its overrides live.
    """
    from fr.workflow.shapes import FR_GOAL_PHASE_DISPATCH

    name = plan.meta.workflow
    if name is None:
        return FR_GOAL_PHASE_DISPATCH

    root = repo_root if repo_root is not None else plan.repo_root
    if root is None:
        raise WorkflowError(
            f"plan {plan.meta.plan!r} names workflow shape {name!r} but its repo root "
            f"is unknown — cannot search repo-authored shapes under "
            f"{REPO_WORKFLOWS_REL}"
        )

    try:
        return resolve_workflow(name, root, shipped_root=shipped_root)
    except WorkflowError as e:
        raise WorkflowError(f"plan {plan.meta.plan!r}: {e}") from e
