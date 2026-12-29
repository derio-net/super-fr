"""A held review of each kind with a laid-out Claude Code session (spec
2026-12-batch-review-convergence): the phase review (a `for_each: phase` member), the lens
review and fr-debugging's review. The session is the test's own (`tests/conftest.py` gives
every test its own `HOME`), written from the captured resume by `tests/scenarios/_sessions.py`;
no test reads the operator's sessions."""

from __future__ import annotations

import importlib.util
import itertools
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from fr.run import units
from fr.run.model import load_run_state

_SPEC = importlib.util.spec_from_file_location(
    "scenario_sessions", Path(__file__).resolve().parents[1] / "scenarios" / "_sessions.py"
)
assert _SPEC is not None and _SPEC.loader is not None
sessions = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sessions)

SESSION = "review-flow-session"
Kind = Literal["phase", "lens", "debug"]
KINDS: tuple[Kind, ...] = ("phase", "lens", "debug")

PHASE_SHAPE = """
workflow: grouped
schema: 1
unit: run
steps:
  - id: plan
    kind: agent
    emits: [plan]
  - id: implement
    kind: agent
    needs: [plan]
    for_each: phase
    emits: [journal:plan]
    steps:
      - id: code
        kind: agent
        agent: worker
        needs: [plan]
        emits: [journal:plan]
      - id: review-phase
        kind: agent
        needs: [journal:plan]
        emits: [journal:plan]
        evidence: [review, reviewer, findings]
  - id: deliver
    kind: cli
    run: "true"
    needs: [journal:plan]
"""


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def commit(repo: Path, files: dict[str, str | None], message: str = "fix(app): it") -> str:
    """Write (or, for None, delete) `files`, commit them; the new HEAD."""
    for rel, text in files.items():
        path = repo / rel
        if text is None:
            git(repo, "rm", "-q", "--", rel)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        git(repo, "add", "--", rel)
    git(repo, "commit", "-qm", message, "--no-verify")
    return git(repo, "rev-parse", "HEAD").strip()


@dataclass(frozen=True)
class Brief:
    """What a checker reads in the text `fr run fix-check` prints for it, and nothing else."""

    start: str
    end: str
    findings: tuple[str, ...]
    files: tuple[str, ...]

    @classmethod
    def read(cls, output: str) -> Brief:
        lines = [line.removeprefix("  ") for line in output.splitlines()]
        block = lines[lines.index("```fix-check") + 1 :]
        block = block[: block.index("```")]
        start, end = (
            next(x for x in block if x.startswith(f"{k}: ")).split(": ")[1] for k in ("from", "to")
        )
        listed = lines[lines.index("Changed files:") + 1 :]
        files = tuple(itertools.takewhile(lambda x: x.startswith("- "), listed))
        findings = tuple(x.split(" | ")[0] for x in block if x.endswith(" | <files>"))
        return cls(start, end, findings, tuple(f.removeprefix("- ") for f in files))

    def lines(self, **states: str) -> list[str]:
        """One line per finding, as the brief asks: every listed file given to the first one."""
        given = [", ".join(self.files) or "none", *("none" for _ in self.findings[1:])]
        return [
            f"{fid} | {states.get(fid.replace('-', '_'), 'fixed')} | {files}"
            for fid, files in zip(self.findings, given, strict=True)
        ]


@dataclass
class Flow:
    """A held review and its session."""

    kind: Kind
    repo: Path
    shipped: Path
    cli: Callable[..., Any]
    step: str
    item: str | None
    first: str
    """The id grammar's first finding id: `p1-r1`, `l-tests-r1`, `d-r1`."""
    run_id: str = ""
    debug_journal: Path | None = None
    session: Any = field(init=False)
    briefs: dict[tuple[str, str], Brief] = field(init=False, default_factory=dict)
    """The brief printed for each round, by its two commits."""

    def __post_init__(self) -> None:
        self.session = sessions.Session(Path.home(), SESSION)

    @property
    def run(self) -> str:
        return self.run_id or ("r" if self.kind == "debug" else "r1")

    @property
    def key(self) -> str:
        return f"{self.item}/{self.step}" if self.item else f"step/{self.step}"

    def ticket(self) -> tuple[str, str]:
        attempt = units.last_attempt(load_run_state(self.repo, self.run), self.key)
        assert attempt is not None and attempt.ticket is not None
        return attempt.ticket.id, attempt.ticket.revision

    def cursor_bytes(self) -> bytes:
        from fr.run.model import run_path

        return run_path(self.repo, self.run).read_bytes()

    def where(self) -> list[str]:
        return ["--step", self.step, *(["--item", self.item] if self.item else [])]

    def fix_check(self, *fixes: str, ticket: str | None = None, revision: str | None = None):
        token, rev = self.ticket()
        out = self.cli(
            "run",
            "fix-check",
            self.run,
            *self.where(),
            "--ticket",
            ticket or token,
            "--revision",
            revision or rev,
            "--fixes",
            ",".join(fixes),
        )
        if out.exit_code == 0:
            brief = Brief.read(out.output)
            self.briefs[brief.start, brief.end] = brief
        return out

    def obedient(self, start: str, end: str, **states: str) -> list[str]:
        """The lines of a checker that does what the brief of `start..end` says: it looks at
        the diff, and gives each file the brief lists to a finding."""
        brief = self.briefs[start, end]
        shown = git(self.repo, "diff", "--no-renames", "--name-only", start, end).splitlines()
        # The brief quotes a path that could be read as words; git does not.
        assert {f.strip('"') for f in brief.files} <= {f.strip('"') for f in shown}, (brief, shown)
        return brief.lines(**states)

    def reviewer_return(self, *rows: str) -> str:
        body = "\n".join(rows) if rows else "none"
        lens = ""
        if self.kind == "lens":
            from tests.unit.lens_review_support import CHANGED

            lens = f"```review-lens\nlens: tests\nexamined: {', '.join(CHANGED)}\n```\n\n"
        return f"Reviewed.\n\n{lens}```review-findings\n{body}\n```\n"

    def review(self, agent: str = "reviewer-1", *rows: str) -> None:
        """A reviewer dispatched now, returning `rows` (default: one `in` finding)."""
        self.session.dispatch(agent, "general-purpose")
        self.session.answer(agent, self.reviewer_return(*(rows or (f"{self.first} | in | x",))))

    def check_return(
        self,
        start: str,
        end: str,
        lines: list[str],
        *,
        unrelated: str = "none",
        new: str = "none",
    ) -> str:
        body = "\n".join([f"from: {start}", f"to: {end}", *lines, f"unrelated: {unrelated}"])
        return f"Checked.\n\n```fix-check\n{body}\n```\n\n```review-findings\n{new}\n```\n"

    def checked(self, n: int, line: str = "", **kw: str) -> str:
        """One whole round: a commit, `fr run fix-check`, and checker `n`'s return: `line`, or
        what the brief asks for while the finding is still open. The commit."""
        end = commit(self.repo, {"src/fix.py": f"fix = {n}\n"})
        out = self.fix_check(self.first)
        assert out.exit_code == 0, out.output
        pending = self.issue().pending_round
        assert pending is not None
        self.session.dispatch(f"checker-{n}", "general-purpose")
        start = pending.results["from"]
        still = {self.first.replace("-", "_"): "open"}
        lines = [line.format(first=self.first)] if line else self.obedient(start, end, **still)
        self.session.answer(f"checker-{n}", self.check_return(start, end, lines, **kw))
        return end

    def issue(self) -> Any:
        """The held (or last) ticket."""
        attempt = units.last_attempt(load_run_state(self.repo, self.run), self.key)
        assert attempt is not None and attempt.ticket is not None
        return attempt.ticket

    def abandon(self) -> None:
        token, revision = self.ticket()
        where = self.where()
        out = self.cli(
            "run", "claim", self.run, *where, "--abandoned", "--ticket", token,
            "--revision", revision,
        )  # fmt: skip
        assert out.exit_code == 0, out.output

    def answer(self, output: str, option: str, *, at: str | None = None) -> str:
        """The operator chooses `option` of the question `output` prints; its request id."""
        rid = request_of(output)
        self.session.operator(f"Request {rid}: what now?", f"{option} {rid}", at=at)
        return rid

    def move_to(self, session: str, monkeypatch: Any) -> Any:
        """The run goes on in another session; the one it was in."""
        before = self.session
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", session)
        self.session = sessions.Session(Path.home(), session)
        return before

    def advance(self, *args: str) -> Any:
        return self.cli("run", "advance", self.run, *args)

    def restart_debug(self) -> None:
        """`fr run reshape --reopen-debug`, and the debug step returned again."""
        assert self.kind == "debug" and self.debug_journal is not None
        out = self.cli("run", "reshape", "r", "--reopen-debug", "--yes")
        assert out.exit_code == 0, out.output
        _debug_done(self.repo, self.cli, self.run, self.debug_journal)

    def journal(self) -> list[Any]:
        """The review's own journal."""
        from fr.journal.model import parse_journal
        from fr.run.evidence.target import EvidenceTarget
        from fr.run.fix_check import journal_of

        state = load_run_state(self.repo, self.run)
        if self.kind == "debug":
            assert self.debug_journal is not None
            return parse_journal(self.debug_journal.read_text())
        return journal_of(self.repo, state, EvidenceTarget("plan", None))

    def resolve(
        self,
        *,
        findings: tuple[tuple[str, str, str], ...] = (),
        reviewer: str = "reviewer-1",
        same_as: dict[str, str] | None = None,
        fixed: tuple[str, ...] = (),
    ):
        """Resolve the review with its record: a review entry, the findings
        `(id, scope, state)` with their resolutions and their `same_as` links, the earlier
        findings recorded `fixed`, and the reviewer named."""
        from fr.record.model import RECORD_SCHEMA_VERSION, record_path

        token, _rev = self.ticket()
        phase = (
            {"phase": 1}
            if self.kind == "phase"
            else ({"global": True} if self.kind == "lens" else {})
        )
        journal: list[dict[str, Any]] = [
            {"kind": "review", "id": f"rev-{self.kind}", "title": "review", "body": "done", **phase}
        ]
        resolves = []
        for fid, scope, state in findings:
            link = {"same_as": (same_as or {})[fid]} if fid in (same_as or {}) else {}
            journal.append(
                {"kind": "finding", "id": fid, "title": fid, "review_scope": scope, **phase, **link}
            )
            if state != "open":
                resolves.append({"id": fid, "state": state, "body": "as checked"})
        resolves += [{"id": fid, "state": "fixed", "body": "the reviewer says so"} for fid in fixed]
        named = f"tests={reviewer}" if self.kind == "lens" else reviewer
        fields: dict[str, Any] = {
            "schema_version": RECORD_SCHEMA_VERSION,
            "run": self.run,
            "step": self.step,
            "ticket": token,
            "outcome": "done",
            "journal": journal,
            "resolves": resolves,
            "evidence": {"review": f"rev-{self.kind}", "reviewer": named},
        }
        if self.item:
            fields["item"] = self.item
        path = record_path(self.repo, self.run, self.step, self.item)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(fields))
        return self.cli(
            "run", "resolve", self.run, *self.where(), "--record", str(path), "--no-advance"
        )


def request_of(output: str) -> str:
    found = re.search(
        r"request (review-rounds-[A-Za-z0-9._-]*[A-Za-z0-9])", " ".join(output.split())
    )
    assert found is not None, output
    return found.group(1)


def _claude(monkeypatch: Any) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    for name in ("FR_HARNESS", "FR_TRANSCRIPT_ROOT", "OPENCODE_SESSION_ID", "PI_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)


def held(
    kind: Kind,
    tmp_path: Path,
    monkeypatch: Any,
    *,
    implementer: str | None = None,
    debug_shape: str | None = None,
    lens_config: str | None = None,
    lenses: tuple[str, ...] = ("tests",),
    quiet: bool = False,
) -> Flow:
    """A review of `kind` issued and held, its session laid out, no reviewer dispatched. A
    phase's `implementer` is dispatched in the session and holds its code unit. `quiet`: fr's
    files live on the `fr` branch, for the debug review, which needs no plan."""
    _claude(monkeypatch)
    if kind == "lens":
        return _lens(tmp_path, lens_config, lenses)
    if kind == "phase":
        return _phase(tmp_path, implementer)
    return _debug(tmp_path, monkeypatch, debug_shape, quiet)


def _cli(repo: Path, shipped: Path) -> Callable[..., Any]:
    from tests.unit.test_run_cli import _invoke

    return lambda *args: _invoke(repo, shipped, list(args))


def _lens(tmp_path: Path, config: str | None, lenses: tuple[str, ...]) -> Flow:
    from tests.unit.lens_review_support import at_lens_review

    repo, shipped, _opened = at_lens_review(tmp_path, lenses=lenses, config=config)
    return Flow("lens", repo, shipped, _cli(repo, shipped), "lens-review", None, "l-tests-r1")


def _phase(tmp_path: Path, implementer: str | None = None) -> Flow:
    from tests.unit.test_run_cli import _repo, _started_grouped_with_plan, _write_shape

    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "grouped", PHASE_SHAPE)
    _started_grouped_with_plan(repo, shipped)
    cli = _cli(repo, shipped)
    commit(repo, {"src/app.py": "app = 1\n"}, "phase 1")
    out = cli("run", "advance", "r1")
    assert out.exit_code == 0, out.output
    if implementer:
        sessions.Session(Path.home(), SESSION).dispatch(implementer, "worker")
        sessions.Session(Path.home(), SESSION).answer(implementer, "Phase 1 done.")
        attempt = units.open_attempt(load_run_state(repo, "r1").steps["implement"], "phase/1/code")
        assert attempt is not None and attempt.ticket is not None
        out = cli(
            "run", "claim", "r1", "--step", "code", "--item", "phase/1", "--agent", implementer,
            "--agent-type", "worker", "--ticket", attempt.ticket.id,
            "--revision", attempt.ticket.revision,
        )  # fmt: skip
        assert out.exit_code == 0, out.output
    for args in (
        ("run", "resolve", "r1", "--step", "code", "--item", "phase/1", "--state", "done"),
        ("run", "advance", "r1"),
    ):
        out = cli(*args)
        assert out.exit_code == 0, out.output
    return Flow("phase", repo, shipped, cli, "review-phase", "phase/1", "p1-r1")


def _quiet_workspace(tmp_path: Path) -> Path:
    from fr.isolation.hostworktree import HostWorktreeTarget

    from tests.unit.settings_repo import make_repo
    from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

    target = make_repo(tmp_path)
    push_quiet_switch(target, QUIET)
    return Path(HostWorktreeTarget(target).up(profile=None, branch="feat/b").worktree)


def _debug(tmp_path: Path, monkeypatch: Any, shape: str | None, quiet: bool) -> Flow:
    from fr.journal.model import append_journal_entry, journal_path

    from tests.unit.shipped_env import defaults_root
    from tests.unit.test_fr_debugging_shape import _entry
    from tests.unit.test_run_cli import _repo, _write_shape
    from tests.unit.test_solo_debug import SHAPE

    root = _quiet_workspace(tmp_path) if quiet else _repo(tmp_path)
    shipped = tmp_path / "shipped"
    monkeypatch.chdir(root)
    _write_shape(shipped, "fr-debugging", shape or SHAPE)
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "workflows")))
    cli = _cli(root, shipped)
    where = ("--branch", "feat/b") if quiet else ("--branch", "b", "--run-id", "r")
    out = cli("run", "start", "fr-debugging", *where)
    assert out.exit_code == 0, (out.output, out.exception)
    run = out.output.split("started run ")[1].split()[0]
    slug = f"{run}--bug" if quiet else "bug"
    journal = journal_path(root, "debug", slug)
    append_journal_entry(journal, slug, _entry("root-cause", "cause"))
    commit(root, {"src/app.py": "app = 1\n"}, "fix(app): the fix")
    _debug_done(root, cli, run, journal)
    out = cli("run", "advance", run)
    assert out.exit_code == 0, (out.output, out.exception)
    return Flow("debug", root, shipped, cli, "review", None, "d-r1", run, journal)


def _debug_done(root: Path, cli: Callable[..., Any], run: str, journal: Path) -> None:
    """The run's `debug` step issued and returned with its record."""
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path

    from tests.unit.test_run_cli import _brief_of

    out = cli("run", "advance", run)
    assert out.exit_code == 0, (out.output, out.exception)
    fields = {
        "schema_version": RECORD_SCHEMA_VERSION,
        "run": run,
        "step": "debug",
        "ticket": _brief_of(str(out.output))["unit"]["ticket"],
        "outcome": "done",
        "emitted": {
            "debug": str(journal.relative_to(root))
            if journal.is_relative_to(root)
            else str(journal)
        },
        "followup": {"schema_version": 1, "none": "Nothing to follow up"},
    }
    path = record_path(root, run, "debug")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(fields))
    out = cli("run", "resolve", run, "--step", "debug", "--record", str(path), "--no-advance")
    assert out.exit_code == 0, (out.output, out.exception)
