"""The walk — spec 2026-10-06-verification-strategies §C (R8, R9, R10, R11).

Two halves, kept apart so the pure one can be read without the other:

- planning and judging (pure): which rows a walk covers, the argv each step
  runs, the `fr-walk: 1` log's header, and whether a log satisfies what
  `deliver` owes (`walk_owed`, `check_walk_log`);
- the driver (`run_walk`): installs the candidate into a throwaway prefix
  through the repo's install contract, runs the smoke and each row's scenario,
  and writes the log. It never touches the operator's installed `fr`: every
  child gets `UV_TOOL_DIR` / `UV_TOOL_BIN_DIR` under the prefix, and the
  operator's resolved `fr` is fingerprinted before and after (gh#683's class).
  From before the install until the last scenario ended it holds up to
  `WALK_CPUS` CPUs of the host's budget (spec 2026-12-batch-compute-admission R13).
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from fr.capacity.host_compute import (
    Grant,
    HostCompute,
    NotGranted,
    ask_for,
    granted_env,
    host_compute,
    take,
    wait_seconds,
)
from fr.capacity.model import CapacityError
from fr.config.space import _REPO, SPACE_DIR, config_relpath, config_space, holds_segment, rel
from fr.verification.effective import install_path, install_problem
from fr.verification.model import StrategyManifest

if TYPE_CHECKING:
    from fr.acceptance.model import Matrix, Row
    from fr.verification.rows import SpecVerification

__all__ = [
    "CANDIDATE_INSTALL",
    "STEP_TIMEOUT_SECONDS",
    "WALK_SCHEMA",
    "WalkError",
    "WalkLog",
    "WalkOwed",
    "WalkPlan",
    "WalkStep",
    "check_walk_log",
    "operator_fr_fingerprint",
    "parse_walk_log",
    "plan_rows",
    "render_argv",
    "run_walk",
    "walk_log_dir",
    "walk_owed",
]

WALK_SCHEMA = 1
CANDIDATE_INSTALL = rel("candidate-install")
STEP_TIMEOUT_SECONDS = 1800
WALK_CPUS = 2
"""The CPUs a walk asks for; it runs with 1 when no more are free."""
SMOKE_VERSION = "smoke:version"
SMOKE_STATUS = "smoke:status"
INSTALL = "install"
OPERATOR_FR = "operator-fr-unchanged"
ROW_PREFIX = "row:"
_SEPARATOR = "---"


Say = Callable[[str], None]


class WalkError(Exception):
    """A walk that cannot run (or a log that cannot be read) — the message
    names the cause."""


# --- what is owed ---------------------------------------------------------------


def _agent_pre_merge(strategy: str | None, repo_root: Path) -> bool:
    from fr.verification.effective import is_post_merge
    from fr.verification.model import RESERVED
    from fr.verification.resolve import resolve_strategy

    if strategy is None or strategy == RESERVED:
        return False
    manifest = resolve_strategy(strategy, repo_root)
    return manifest.driver == "agent" and not is_post_merge(strategy, repo_root)


@dataclass(frozen=True)
class WalkOwed:
    """What `deliver` owes a walk for: the agent-driven pre-merge rows citing
    the run's spec, and the run-level strategy when that is agent-driven
    pre-merge too. Owed when either is present.

    `strategy` is the one strategy a log must have walked: the run-level one,
    else the owed rows' common one (`None` when they share none — each row's
    coverage then refuses the rows a single log could not walk)."""

    rows: tuple[Row, ...] = ()
    run_strategy: str | None = None
    strategy: str | None = None

    @property
    def owed(self) -> bool:
        return bool(self.rows) or self.run_strategy is not None


def walk_owed(
    matrix: Matrix, spec_ref: str, verification: SpecVerification, repo_root: Path
) -> WalkOwed:
    """Whether a walk is owed (§C). A spec with no `## Verification` section
    gives the run no strategy, so only a row's own `verify:` can make it owed —
    which is how an in-flight run delivers unchanged. A strategy that does not
    resolve raises `StrategyError`."""
    from fr.requirements import rows_citing

    rows = tuple(
        r
        for r in rows_citing(matrix, spec_ref)
        if _agent_pre_merge(verification.strategy(r), repo_root)
    )
    section = verification.section
    run_level: str | None = None
    if section is not None:
        candidate = section.strategy or verification.shape_default
        if _agent_pre_merge(candidate, repo_root):
            run_level = candidate
    row_strategies = {verification.strategy(r) for r in rows}
    common = row_strategies.pop() if len(row_strategies) == 1 else None
    return WalkOwed(rows=rows, run_strategy=run_level, strategy=run_level or common)


def plan_rows(
    matrix: Matrix,
    spec_ref: str,
    verification: SpecVerification,
    strategy: str,
    only: Sequence[str] = (),
) -> list[Row]:
    """The rows citing the spec whose effective strategy is `strategy`,
    narrowed to `only` when given. Raises `WalkError` for a `--row` that is not
    one of them."""
    from fr.requirements import rows_citing

    covered = [r for r in rows_citing(matrix, spec_ref) if verification.strategy(r) == strategy]
    if only:
        known = {r.id for r in covered}
        unknown = [i for i in only if i not in known]
        if unknown:
            raise WalkError(
                f"--row {unknown[0]!r} is not a row of this run on strategy {strategy!r} "
                f"(rows: {', '.join(sorted(known)) or 'none'})"
            )
        covered = [r for r in covered if r.id in set(only)]
    return covered


def render_argv(template: Sequence[str], values: Mapping[str, str]) -> list[str]:
    """`template` with each `{name}` replaced by `values[name]`."""
    out: list[str] = []
    for arg in template:
        for name, value in values.items():
            arg = arg.replace("{" + name + "}", value)
        out.append(arg)
    return out


# --- the log ----------------------------------------------------------------------


@dataclass(frozen=True)
class WalkStep:
    name: str
    exit: int
    seconds: float


@dataclass(frozen=True)
class WalkLog:
    run: str
    strategy: str
    code_tree: str
    harness: str
    model: str
    steps: tuple[WalkStep, ...]
    body: str = ""
    manifest_source: str = ""
    manifest_sha256: str = ""
    """Where the walked strategy's manifest resolved from, and its bytes'
    sha256 (`fr.verification.resolve.strategy_identity`)."""

    @property
    def rows(self) -> tuple[str, ...]:
        return tuple(s.name.removeprefix(ROW_PREFIX) for s in self.steps if _is_row(s.name))

    @property
    def passed(self) -> bool:
        return all(s.exit == 0 for s in self.steps)

    def render(self) -> str:
        header = {
            "fr-walk": WALK_SCHEMA,
            "run": self.run,
            "strategy": self.strategy,
            "code_tree": self.code_tree,
            "harness": self.harness,
            "model": self.model,
            "manifest_source": self.manifest_source,
            "manifest_sha256": self.manifest_sha256,
            "steps": [
                {"name": s.name, "exit": s.exit, "seconds": round(s.seconds, 2)} for s in self.steps
            ],
        }
        return f"{_SEPARATOR}\n{yaml.safe_dump(header, sort_keys=False)}{_SEPARATOR}\n{self.body}"


def _is_row(name: str) -> bool:
    return name.startswith(ROW_PREFIX)


def parse_walk_log(text: str) -> WalkLog:
    """The log's header, or `WalkError` naming why `text` is not a log
    `fr verification walk` wrote."""
    lines = text.split("\n")
    if not lines or lines[0] != _SEPARATOR:
        raise WalkError("not a walk log — it has no `fr-walk: 1` header")
    try:
        end = lines.index(_SEPARATOR, 1)
    except ValueError as e:
        raise WalkError("not a walk log — its header is never closed") from e
    try:
        header = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError as e:
        raise WalkError(f"not a walk log — its header is not YAML: {e}") from e
    if not isinstance(header, dict) or header.get("fr-walk") != WALK_SCHEMA:
        raise WalkError(f"not a walk log — its header lacks `fr-walk: {WALK_SCHEMA}`")
    try:
        steps = tuple(
            WalkStep(str(s["name"]), int(s["exit"]), float(s["seconds"])) for s in header["steps"]
        )
        return WalkLog(
            run=str(header["run"]),
            strategy=str(header["strategy"]),
            code_tree=str(header["code_tree"]),
            harness=str(header["harness"]),
            model=str(header["model"]),
            steps=steps,
            body="\n".join(lines[end + 1 :]),
            manifest_source=str(header["manifest_source"]),
            manifest_sha256=str(header["manifest_sha256"]),
        )
    except (KeyError, TypeError, ValueError) as e:
        raise WalkError(f"not a walk log — its header is incomplete ({e!r})") from e


def check_walk_log(
    log: WalkLog,
    owed: WalkOwed,
    head_tree: str,
    *,
    run: str,
    manifest: tuple[str, str] | None = None,
) -> list[str]:
    """Every reason `log` does not satisfy `owed` for `run` at `head_tree`
    (empty when it does): another run's or strategy's log, a manifest other
    than `manifest` (`(source, sha256)` of what the strategy resolves to now),
    the stale tree, each failing step, a missing smoke, each owed row it does
    not cover — each naming its cause."""
    problems: list[str] = []
    if manifest is not None and (log.manifest_source, log.manifest_sha256) != manifest:
        problems.append(
            f"the walk ran strategy {log.strategy!r} from manifest {log.manifest_source} "
            f"@{log.manifest_sha256[:12]}, but it resolves to {manifest[0]} "
            f"@{manifest[1][:12]} now — the strategy changed since; walk again"
        )
    if log.run != run:
        problems.append(f"the walk is of run {log.run!r}, not {run!r}")
    if owed.strategy is not None and log.strategy != owed.strategy:
        problems.append(
            f"the walk is of strategy {log.strategy!r}, but this run owes {owed.strategy!r}"
        )
    if log.code_tree != head_tree:
        problems.append(
            f"the walk covers code tree {log.code_tree[:12]} but HEAD's is {head_tree[:12]} — "
            "the code changed since it ran; walk again"
        )
    names = {s.name for s in log.steps}
    problems += [f"step {s.name!r} failed (exit {s.exit})" for s in log.steps if s.exit != 0]
    problems += [
        f"the smoke is missing ({step!r} is not in the log)"
        for step in (INSTALL, SMOKE_VERSION, SMOKE_STATUS)
        if step not in names
    ]
    covered = set(log.rows)
    problems += [
        f"row {r.id!r} is not covered by the walk" for r in owed.rows if r.id not in covered
    ]
    return problems


def walk_log_dir(run: str) -> Path:
    return Path.home() / ".cache" / "fr" / "walks" / run


# --- the operator's fr ------------------------------------------------------------


def operator_fr_fingerprint(env: Mapping[str, str]) -> tuple[str, int, int] | None:
    """What the operator's resolved `fr` is — the `FR_HARNESS_FR` pin, else the
    one on PATH: its target, mtime and size. `None` when there is none to
    protect."""
    found = env.get("FR_HARNESS_FR") or shutil.which("fr", path=env.get("PATH"))
    if not found:
        return None
    try:
        target = os.path.realpath(found)
        st = os.stat(target)
    except OSError:
        return (found, -1, -1)
    return (target, st.st_mtime_ns, st.st_size)


# --- the driver -------------------------------------------------------------------


@dataclass(frozen=True)
class _Ran:
    step: WalkStep
    output: str


def _run(name: str, argv: Sequence[str], cwd: Path, env: Mapping[str, str]) -> tuple[_Ran, str]:
    """Run `argv`; `(record, stdout)`. A command that cannot start or times out
    is a failed step, never an exception — the log is the report."""
    started = time.monotonic()
    try:
        proc = subprocess.run(
            list(argv),
            cwd=cwd,
            env=dict(env),
            capture_output=True,
            text=True,
            timeout=STEP_TIMEOUT_SECONDS,
            check=False,
        )
        code, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as e:
        partial = e.stdout or ""
        out = partial.decode() if isinstance(partial, bytes) else partial
        code, err = 124, f"timed out after {STEP_TIMEOUT_SECONDS}s"
    except OSError as e:
        code, out, err = 127, "", f"cannot run {argv[0]!r}: {e}"
    seconds = time.monotonic() - started
    shown = f"$ {' '.join(argv)}\n{out}{err}"
    return _Ran(WalkStep(name, code, seconds), shown), out


@dataclass(frozen=True)
class WalkPlan:
    """What a walk runs and vouches for: the strategy, the rows and the code tree of HEAD."""

    manifest: StrategyManifest
    rows: tuple[Row, ...]
    code_tree: str


def _check(
    repo_root: Path, plan: WalkPlan, client: Path | None, forge: object | None
) -> dict[str, Path]:
    """Refuse a walk that cannot run; else the scenario of each row."""
    manifest = plan.manifest
    _protected(repo_root, manifest, forge, plan.rows)
    _contract(repo_root, manifest)
    if manifest.source == "prerelease":
        raise WalkError(
            f"strategy {manifest.verification!r} installs from a pre-release, which `walk` "
            "does not run: the row is walked by its op (`fr ops stub` proposes it with the "
            "route) through `fr ops gate --run <id> --gate ops-pre`"
        )
    scenarios: dict[str, Path] = {}
    for row in plan.rows:
        if not row.scenario:
            raise WalkError(f"row {row.id!r} names no `scenario` — an agent-driven walk needs one")
        path = repo_root / row.scenario
        if not path.is_file():
            raise WalkError(f"row {row.id!r}: scenario {row.scenario!r} does not exist")
        scenarios[row.id] = path
    if client is not None and not client.is_dir():
        raise WalkError(f"--client {client} is not a directory")
    return scenarios


@dataclass(frozen=True)
class _Prepared:
    """All that the walk vouches for: its plan, the scenario of each row, and the source and
    hash of the strategy's manifest."""

    plan: WalkPlan
    scenarios: dict[str, Path]
    identity: tuple[str, str]


def _same_after_wait(before: _Prepared, prepare: Callable[[], _Prepared]) -> None:
    """Refuse when what the walk read before it waited for its CPUs is no longer so: it would
    install and run one code and vouch for another."""
    changed = "changed while the walk waited for its CPUs, and nothing ran"
    try:
        now = prepare()
    except WalkError as exc:
        raise WalkError(
            "the walk could not confirm, after it waited for its CPUs, what it read before, "
            f"and nothing ran: {exc}"
        ) from exc
    if now.plan.code_tree != before.plan.code_tree:
        raise WalkError(f"the code {changed}: HEAD has another code tree; walk again")
    if now != before:
        raise WalkError(f"the strategy or the rows {changed}; walk again")


def _take_cpus(
    cap: HostCompute, argv: Sequence[str], repo_root: Path, env: Mapping[str, str], say: Say
) -> tuple[Grant, str]:
    """The walk's CPUs, from the grant it runs inside, else from the host's budget, and the
    line that says them."""
    ask = ask_for(
        argv,
        env,
        str(repo_root),
        command="fr verification walk",
        tool=None,
        asked=WALK_CPUS,
        least=1,
        lowerable=True,
        workers=1,
    )
    try:
        return take(cap, ask, wait_seconds(None, env), say)
    except (CapacityError, NotGranted) as exc:
        raise WalkError(f"the walk got no CPUs, and nothing ran: {exc}") from exc


def _contract(repo_root: Path, manifest: StrategyManifest) -> None:
    """R8: the install template's program must exist in the repo and be
    executable — and a repo without it is told so BY NAME."""
    if not manifest.install:
        raise WalkError(
            f"strategy {manifest.verification!r} has no install — there is nothing to walk"
        )
    problem = install_problem(manifest, repo_root)
    if problem is not None:
        raise WalkError(problem)


def _repo_values(repo_root: Path) -> dict[str, str]:
    """The walk's values that name the checkout (the others are throwaway paths no `.fr/`
    segment can come from)."""
    return {"repo": str(repo_root), "worktree": str(repo_root), "source": str(repo_root)}


def _guard_elements(
    repo_root: Path, manifest: StrategyManifest, rows: Sequence[Row] = ()
) -> list[str]:
    """The configuration-space paths among every element of the install and scenario argv
    (spec 2026-11-28-s1-followups R11), and a `WalkError` for any other element holding a
    `.fr/` segment: only a whole path can run from the exported tip. Under `repo` nothing is
    asked and nothing changes."""
    from fr.config.space import _REPO, config_relpath, config_space, holds_segment

    if config_space(repo_root).placement == _REPO:
        return []
    found: list[str] = []
    # The install once, and the scenario once per row with that row's own path rendered in
    # (p3-r1): a scenario file in or through the configuration space is judged before the
    # install runs.
    scenarios = [str(repo_root / r.scenario) for r in rows if r.scenario] or [""]
    renders = [render_argv(manifest.install or (), _repo_values(repo_root))]
    for scenario in scenarios:
        values = {**_repo_values(repo_root), "scenario": scenario}
        renders.append(render_argv(manifest.scenario or ("{scenario}",), values))
    for argv in renders:
        for element in argv:
            rel = config_relpath(element, repo_root)
            if rel is not None:
                found.append(rel)
            elif holds_segment(element):
                raise _segment_error(element)
    return found


def _segment_error(element: str) -> WalkError:
    return WalkError(
        f"fr will not run the walk: argv element {element!r} holds a `.fr/` path in a form "
        "fr cannot run from the reviewed tip of the configuration branch; name the file as "
        "a whole argument (.fr/<file>)"
    )


def _protected(
    repo_root: Path, manifest: StrategyManifest, forge: object | None, rows: Sequence[Row] = ()
) -> None:
    """Spec 2026-11-19-event-driven-a-la-carte R7, 2026-11-28-s1-followups R11: under quiet
    and stealth a program or file the install or scenario template reads from the
    configuration branch (`.fr/candidate-install`, any element) runs only when the forge
    enforces a pull-request rule on that branch, and only as its freshly fetched tip has it
    (review p3-r2, `protection.export_checked`); *forge* is the client to ask (None: the
    repo's own). Asked before anything runs, so a refusal leaves nothing half done."""
    in_config = _guard_elements(repo_root, manifest, rows)
    if in_config:
        _program(in_config[0], repo_root, forge, "run the candidate install")


def _program(argv0: str, repo_root: Path, forge: object | None, what: str = "") -> str:
    """The repo-relative program *argv0*'s path. One in the configuration space under quiet
    or stealth passes the protection guard and runs from the exported fetched tip, never the
    configuration checkout (R7, review p3-r2), so no template reaches it unguarded."""
    from fr.config.space import config_space, in_space
    from fr.config.tip import export_checked
    from fr.settings import SettingsError

    if not in_space(argv0) and argv0 != SPACE_DIR:
        return str(install_path(argv0, repo_root))
    try:
        space = config_space(repo_root)
        if space.ref is None:
            return str(install_path(argv0, repo_root))
        out = export_checked(space, forge, what or f"run {argv0}")
        return str(out / space.tree_path(argv0))
    except SettingsError as exc:
        raise WalkError(str(exc)) from exc


def run_walk(
    *,
    repo_root: Path,
    run: str,
    read_plan: Callable[[], WalkPlan],
    model: str,
    harness: str,
    client: Path | None = None,
    env: Mapping[str, str] | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    forge: object | None = None,
    say: Say = lambda _line: None,
) -> tuple[Path, WalkLog]:
    """Install, smoke, scenarios; write the log; return `(path, log)`.

    *read_plan* reads what to walk, and raises `WalkError` when HEAD's code tree is not what
    is on disk. It is asked before the walk waits for its CPUs, which can take long, and
    again after: a walk whose plan, code, manifest or checks no longer hold then runs nothing.
    *say* is told why the walk waits and what it was granted.

    Raises `WalkError` before anything runs for a missing contract, scenario or
    unsupported source, or when it gets no CPUs, and AFTER the log is written
    when the install moved the operator's `fr` — that is a failure louder than
    any step's exit code. The
    log says so too (review p3-r3): the operator's `fr` is fingerprinted right
    after the install (a moved one stops the walk there) and again at the end,
    and a change is a failing `operator-fr-unchanged` step, so the log never
    reads as a pass `deliver` would take.
    """
    from fr.verification.resolve import strategy_identity

    base = dict(os.environ if env is None else env)

    def current_identity(manifest: StrategyManifest) -> tuple[str, str]:
        identity = strategy_identity(manifest.verification, repo_root)
        if manifest._quiet_identity is not None and identity != manifest._quiet_identity:
            raise WalkError(
                "the quiet verification strategy changed or lost authority; start again"
            )
        return identity

    def prepare() -> _Prepared:
        plan = read_plan()
        scenarios = _check(repo_root, plan, client, forge)
        return _Prepared(plan, scenarios, current_identity(plan.manifest))

    prepared = prepare()
    plan, scenarios = prepared.plan, prepared.scenarios
    manifest, rows = plan.manifest, plan.rows
    manifest_source, manifest_sha256 = prepared.identity
    cap = host_compute()
    grant: Grant | None = None
    prefix = Path(tempfile.mkdtemp(prefix="fr-walk-")).resolve()
    # Throwaway (review p3-r8): removed once the log is written and the
    # operator's fr checked — whatever the walk's outcome.
    try:
        argv = ["fr", "verification", "walk", run, manifest.verification, *scenarios]
        grant, granted = _take_cpus(cap, argv, repo_root, base, say)
        say(granted)
        _same_after_wait(prepared, prepare)
        before = operator_fr_fingerprint(base)
        bin_dir = prefix / "bin"
        child = {
            **{k: v for k, v in granted_env(base, grant).items() if k != "FR_HARNESS_FR"},
            "UV_TOOL_DIR": str(prefix / "uv-tools"),
            "UV_TOOL_BIN_DIR": str(bin_dir),
            "FR_WALK_PREFIX": str(prefix),
            "PATH": f"{bin_dir}{os.pathsep}{base.get('PATH', '')}",
        }
        fixture = prefix / "fixture"
        values = {
            "repo": str(repo_root),
            "worktree": str(repo_root),
            "prefix": str(prefix),
            "bin": str(bin_dir),
            "fixture": str(fixture),
            "client": str(client) if client is not None else str(fixture),
            "source": str(repo_root),
        }
        ran: list[_Ran] = []
        space = config_space(repo_root)
        guarded = space.placement != _REPO

        def record(name: str, argv: Sequence[str], cwd: Path) -> str:
            from_config = name == INSTALL or name.startswith(ROW_PREFIX)
            if manifest._quiet_identity is not None and from_config:
                current_identity(manifest)
            if guarded and from_config:
                from fr.config.tip import check_exports
                from fr.settings import SettingsError

                try:
                    check_exports(space, argv)
                except SettingsError as exc:
                    raise WalkError(str(exc)) from exc
            r, out = _run(name, argv, cwd, child)
            ran.append(r)
            return out

        def render_template(template: Sequence[str], **extra: str) -> list[str]:
            argv = render_argv(template, {**values, **extra})
            # Under quiet and stealth every element naming the configuration space runs
            # from the exported tip (R11); another form holding a `.fr/` segment is refused.
            if guarded:
                for i, element in enumerate(list(argv)):
                    rel = config_relpath(element, repo_root)
                    if rel is not None:
                        argv[i] = _program(rel, repo_root, forge)
                    elif holds_segment(element):
                        raise _segment_error(element)
            # A repo-relative program runs from the repo.
            if "/" in argv[0] and not os.path.isabs(argv[0]):
                argv[0] = _program(argv[0], repo_root, forge)
            return argv

        def operator_fr_moved() -> str | None:
            """A failing `operator-fr-unchanged` step when the operator's `fr` is
            no longer what it was before the walk; the change, else `None`."""
            after = operator_fr_fingerprint(base)
            if after == before:
                return None
            change = f"{before} -> {after}"
            ran.append(
                _Ran(
                    WalkStep(OPERATOR_FR, 1, 0.0),
                    f"the operator's own fr changed ({change}) — a candidate install must "
                    "stay inside its prefix (gh#683)\n",
                )
            )
            return change

        assert manifest.install is not None
        install = render_template(manifest.install)
        out = record(INSTALL, install, repo_root)
        moved = operator_fr_moved()
        if moved is None and ran[-1].step.exit == 0:
            tool = next((ln.strip() for ln in reversed(out.splitlines()) if ln.strip()), "")
            if not tool:
                ran[-1] = _Ran(
                    WalkStep(INSTALL, 1, ran[-1].step.seconds),
                    ran[-1].output + "\nthe install printed no tool name on its last line\n",
                )
            else:
                tool_path = str(bin_dir / tool)
                fixture.mkdir()
                record("smoke:fixture", ["git", "init", "-q", str(fixture)], prefix)
                record(SMOKE_VERSION, [tool_path, "--version"], prefix)
                record(SMOKE_STATUS, [tool_path, "status"], fixture)
                for row in rows:
                    if client is not None:
                        cwd = client
                    else:
                        cwd = prefix / f"work-{row.id}"
                        shutil.copytree(fixture, cwd)
                    argv = render_template(
                        manifest.scenario or ("{scenario}",), scenario=str(scenarios[row.id])
                    )
                    if not _is_executable(Path(argv[0])) and Path(argv[0]).is_file():
                        argv = ["sh", *argv]
                    record(f"{ROW_PREFIX}{row.id}", argv, cwd)

        if moved is None:
            moved = operator_fr_moved()
        steps = tuple(r.step for r in ran)
        body = "\n".join(f"=== {r.step.name} (exit {r.step.exit}) ===\n{r.output}" for r in ran)
        log = WalkLog(
            run=run,
            strategy=manifest.verification,
            code_tree=plan.code_tree,
            harness=harness,
            model=model,
            steps=steps,
            body=body,
            manifest_source=manifest_source,
            manifest_sha256=manifest_sha256,
        )
        directory = walk_log_dir(run)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{now().strftime('%Y%m%dT%H%M%SZ')}.log"
        path.write_text(log.render())
        if moved is not None:
            raise WalkError(
                f"the install changed the operator's own fr ({moved}) — a candidate "
                "install must stay inside its prefix; the log was written to " + str(path)
            )
        return path, log
    finally:
        if grant is not None:
            cap.end(grant)
        shutil.rmtree(prefix, ignore_errors=True)


def _is_executable(path: Path) -> bool:
    try:
        return bool(path.stat().st_mode & stat.S_IXUSR)
    except OSError:
        return False
