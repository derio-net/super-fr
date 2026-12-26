"""A held review of each kind with a laid-out Claude Code session (spec
2026-12-batch-review-convergence): the phase review (a `for_each: phase` member), the lens
review and fr-debugging's review. The session is the test's own (`tests/conftest.py` gives
every test its own `HOME`), written from the captured resume by `tests/scenarios/_sessions.py`;
no test reads the operator's sessions."""

from __future__ import annotations

import importlib.util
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


def commit(repo: Path, files: dict[str, str | None], message: str = "fix") -> str:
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
    session: Any = field(init=False)

    def __post_init__(self) -> None:
        self.session = sessions.Session(Path.home(), SESSION)

    @property
    def run(self) -> str:
        return "r" if self.kind == "debug" else "r1"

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
        return self.cli(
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

    def resolve(
        self, *, findings: tuple[tuple[str, str, str], ...] = (), reviewer: str = "reviewer-1"
    ):
        """Resolve the review with its record: a review entry, the findings
        `(id, scope, state)` with their resolutions, and the reviewer named."""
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
            journal.append(
                {"kind": "finding", "id": fid, "title": fid, "review_scope": scope, **phase}
            )
            if state != "open":
                resolves.append({"id": fid, "state": state, "body": "as checked"})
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


def _claude(monkeypatch: Any) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    for name in ("FR_HARNESS", "FR_TRANSCRIPT_ROOT", "OPENCODE_SESSION_ID", "PI_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)


def held(kind: Kind, tmp_path: Path, monkeypatch: Any, *, implementer: str | None = None) -> Flow:
    """A review of `kind` issued and held, its session laid out, no reviewer dispatched. A
    phase's `implementer` is dispatched in the session and holds its code unit."""
    _claude(monkeypatch)
    if kind == "lens":
        return _lens(tmp_path)
    if kind == "phase":
        return _phase(tmp_path, implementer)
    return _debug(tmp_path, monkeypatch)


def _cli(repo: Path, shipped: Path) -> Callable[..., Any]:
    from tests.unit.test_run_cli import _invoke

    return lambda *args: _invoke(repo, shipped, list(args))


def _lens(tmp_path: Path) -> Flow:
    from tests.unit.lens_review_support import at_lens_review

    repo, shipped, _opened = at_lens_review(tmp_path, lenses=("tests",))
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


def _debug(tmp_path: Path, monkeypatch: Any) -> Flow:
    from fr.artifacts.layout import repo_rel
    from fr.journal.model import append_journal_entry
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path

    from tests.unit.shipped_env import defaults_root
    from tests.unit.test_fr_debugging_shape import _entry
    from tests.unit.test_run_cli import _brief_of, _repo, _write_shape
    from tests.unit.test_solo_debug import SHAPE

    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    monkeypatch.chdir(root)
    _write_shape(shipped, "fr-debugging", SHAPE)
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "workflows")))
    cli = _cli(root, shipped)

    def ok(*args: str) -> str:
        out = cli(*args)
        assert out.exit_code == 0, (out.output, out.exception)
        return str(out.output)

    ok("run", "start", "fr-debugging", "--branch", "b", "--run-id", "r")
    ticket = _brief_of(ok("run", "advance", "r"))["unit"]["ticket"]
    journal = repo_rel("journal-debug", "bug")
    append_journal_entry(root / journal, "bug", _entry("root-cause", "cause"))
    commit(root, {"src/app.py": "app = 1\n"}, "the fix")
    fields = {
        "schema_version": RECORD_SCHEMA_VERSION,
        "run": "r",
        "step": "debug",
        "ticket": ticket,
        "outcome": "done",
        "emitted": {"debug": journal},
        "followup": {"schema_version": 1, "none": "Nothing to follow up"},
    }
    path = record_path(root, "r", "debug")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(fields))
    ok("run", "resolve", "r", "--step", "debug", "--record", str(path), "--no-advance")
    ok("run", "advance", "r")
    return Flow("debug", root, shipped, cli, "review", None, "d-r1")
