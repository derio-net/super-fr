"""`fr pr settle` through the CLI over a fake forge (spec 2026-11-23-pr-readiness-wait R2-R5,
R11)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.gh import GhError
from fr.ghclient import UnsupportedForgeOperation
from typer.testing import CliRunner

from tests.unit.settings_repo import git, land_on_main, make_repo

runner = CliRunner()
REPO = "derio-net/sandbox"
READS = frozenset({"open_pr_for_head", "pr_view", "pr_checks", "required_check_names"})


class Forge:
    """A read-only fake: any method not listed here is a write and fails the test."""

    def __init__(
        self,
        *,
        open_pr: int | None = 7,
        view: dict[str, Any] | None = None,
        checks: list[dict[str, Any]] | None = None,
        required: list[str] | None = None,
        unsupported: str | None = None,
        error: str | None = None,
        exc: Exception | None = None,
    ) -> None:
        self.open_pr = open_pr
        self.view = view or {
            "state": "OPEN",
            "head_oid": "c" * 40,
            "base_ref": "main",
            "mergeable": "MERGEABLE",
            "merge_state": "CLEAN",
        }
        self.checks = [{"name": "ci-ok", "bucket": "pass"}] if checks is None else checks
        self.required = required or []
        self.unsupported = unsupported
        self.error = error
        self.exc = exc or GhError("HTTP 502 bad gateway")
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def _call(self, op: str, *args: Any) -> None:
        self.calls.append((op, args))
        if op == self.unsupported:
            raise UnsupportedForgeOperation(op, "glab")
        if op == self.error:
            raise self.exc

    def open_pr_for_head(self, repo: str, branch: str) -> dict[str, Any] | None:
        self._call("open_pr_for_head", repo, branch)
        if self.open_pr is None:
            return None
        return {"number": self.open_pr, "url": f"https://github.com/{repo}/pull/{self.open_pr}"}

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self._call("pr_view", repo, number)
        return self.view

    def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
        self._call("pr_checks", repo, number)
        return self.checks

    def required_check_names(self, repo: str, base: str) -> list[str]:
        self._call("required_check_names", repo, base)
        return self.required

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        raise AssertionError(f"fr pr settle called {name}: it may only read")

    @property
    def ops(self) -> list[str]:
        return [op for op, _ in self.calls]


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = make_repo(tmp_path)
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / ".github" / "workflows" / "ci.yml").write_text("on: pull_request\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "ci")
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "-b", "feat/other")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.setattr("fr.commands.pr_cmd.origin_slug", lambda _root: REPO)
    monkeypatch.setattr("fr.commands.push_cmd.branch_runs", lambda _root: [])
    return root


def _run(monkeypatch: pytest.MonkeyPatch, forge: Forge, *args: str) -> Any:
    monkeypatch.setattr("fr.commands.pr_cmd.client_for", lambda _root: forge)
    return runner.invoke(app, ["pr", "settle", "--wait", "0", *args])


def test_a_clean_green_pr_exits_0(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    forge = Forge()
    result = _run(monkeypatch, forge)
    assert result.exit_code == 0, result.output
    assert "conflicts (fix, default): clean" in result.output
    assert "ci (fix, default): green" in result.output
    assert set(forge.ops) <= READS


def test_the_pr_comes_from_the_run_cursor_first(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "fr.commands.push_cmd.branch_runs",
        lambda _root: [SimpleNamespace(pr=f"https://github.com/{REPO}/pull/42", steps={})],
    )
    forge = Forge()
    assert _run(monkeypatch, forge).exit_code == 0
    assert "open_pr_for_head" not in forge.ops
    assert ("pr_view", (REPO, 42)) in forge.calls


def test_the_pr_is_found_by_head_without_a_cursor(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forge = Forge(open_pr=9)
    assert _run(monkeypatch, forge).exit_code == 0
    assert ("open_pr_for_head", (REPO, "feat/other")) in forge.calls
    assert ("pr_view", (REPO, 9)) in forge.calls


def test_no_open_pr_exits_2(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run(monkeypatch, Forge(open_pr=None))
    assert result.exit_code == 2
    assert "no open pull request" in result.output


def _recorded(monkeypatch: pytest.MonkeyPatch, number: int = 42) -> None:
    monkeypatch.setattr(
        "fr.commands.push_cmd.branch_runs",
        lambda _root: [SimpleNamespace(pr=f"https://github.com/{REPO}/pull/{number}", steps={})],
    )


class _ByNumber(Forge):
    """A view per PR number: the recorded one in *state*, any other open."""

    def __init__(self, recorded_state: str, **kw: Any) -> None:
        super().__init__(**kw)
        self.recorded_state = recorded_state

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self._call("pr_view", repo, number)
        return {**self.view, "state": self.recorded_state if number == 42 else "OPEN"}


def test_a_merged_recorded_pr_with_none_open_is_settled(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review l-errors-r5: a merged PR has nothing left to settle."""
    _recorded(monkeypatch)
    forge = _ByNumber("MERGED", open_pr=None)

    result = _run(monkeypatch, forge)

    assert result.exit_code == 0, result.output
    assert "merged" in result.output and "pull/42" in result.output


def test_a_closed_recorded_pr_with_none_open_refuses_with_the_next_step(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _recorded(monkeypatch)

    result = _run(monkeypatch, _ByNumber("CLOSED", open_pr=None))

    assert result.exit_code == 2, result.output
    assert "pull/42" in result.output and "CLOSED" in result.output
    assert "reopen it" in result.output and "fr pr create" in result.output


@pytest.mark.parametrize("state", ["MERGED", "CLOSED"])
def test_a_recorded_pr_that_is_not_open_falls_back_to_the_open_one(
    repo: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    _recorded(monkeypatch)
    forge = _ByNumber(state, open_pr=7)

    result = _run(monkeypatch, forge)

    assert result.exit_code == 0, result.output
    assert "ci (fix, default): green" in result.output
    assert ("pr_view", (REPO, 7)) in forge.calls


@pytest.mark.parametrize(
    "branch",
    [
        "feat/batch-x",
        "fix/batch-x",
        "chore/closeout-2026-11-23-1",
        "chore/closeout-feat-batch-x",
        "chore/triage-state-s-wave-2",
        "chore/ops-p",
    ],
)
@pytest.mark.parametrize("modes", ["fix/fix", "report/off", "off/off"])
def test_a_managed_branch_reads_nothing_and_exits_0(
    repo: Path, monkeypatch: pytest.MonkeyPatch, branch: str, modes: str
) -> None:
    conflicts, ci = modes.split("/")
    git(repo, "checkout", "-q", "main")
    land_on_main(repo, f"git:\n  settle:\n    conflicts: '{conflicts}'\n    ci: '{ci}'\n")
    git(repo, "checkout", "-q", "-b", branch)
    forge = Forge(open_pr=None)
    result = _run(monkeypatch, forge)
    assert result.exit_code == 0, result.output
    assert "managed" in result.output and "wave driver" in result.output
    assert forge.calls == []


@pytest.mark.parametrize(
    "branch", ["chore/archive-p", "chore/closeout-2026-11-23-feat-x", "feat/other"]
)
def test_an_unmanaged_branch_is_settled(
    repo: Path, monkeypatch: pytest.MonkeyPatch, branch: str
) -> None:
    git(repo, "checkout", "-q", "-B", branch)
    forge = Forge()
    assert _run(monkeypatch, forge).exit_code == 0
    assert "pr_view" in forge.ops


MODE_PAIRS = [
    f"{c}/{ci}"
    for c in ("off", "report", "fix")
    for ci in ("off", "report", "fix")
    if (c, ci) != ("off", "off")
]


def _set_modes(repo: Path, pair: str) -> None:
    conflicts, ci = pair.split("/")
    git(repo, "checkout", "-q", "main")
    land_on_main(repo, f"git:\n  settle:\n    conflicts: '{conflicts}'\n    ci: '{ci}'\n")
    git(repo, "checkout", "-q", "feat/other")


@pytest.mark.parametrize("pair", MODE_PAIRS)
@pytest.mark.parametrize("op", ["open_pr_for_head", "pr_view", "pr_checks", "required_check_names"])
def test_an_unsupported_read_is_unsupported_and_exits_0(
    repo: Path, monkeypatch: pytest.MonkeyPatch, op: str, pair: str
) -> None:
    _set_modes(repo, pair)
    forge = Forge(unsupported=op)
    result = _run(monkeypatch, forge)
    assert result.exit_code == 0, result.output
    if op in forge.ops:
        assert "unsupported" in result.output and "glab" in result.output
    else:  # CI under off: the checks are never read
        assert pair.endswith("/off") and op in {"pr_checks", "required_check_names"}


@pytest.mark.parametrize("pair", MODE_PAIRS)
@pytest.mark.parametrize("cls", ["glab", "tea"])
def test_the_real_glab_and_tea_clients_give_unsupported(
    repo: Path, monkeypatch: pytest.MonkeyPatch, cls: str, pair: str
) -> None:
    from fr.real_glabclient import RealGlabClient
    from fr.real_teaclient import RealTeaClient

    _set_modes(repo, pair)
    client = RealGlabClient() if cls == "glab" else RealTeaClient()
    monkeypatch.setattr("fr.commands.pr_cmd.client_for", lambda _root: client)
    result = runner.invoke(app, ["pr", "settle", "--wait", "0", "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert (data["conflict_state"], data["ci_state"]) == ("unsupported", "unsupported")
    assert data["exit_code"] == 0
    assert client.backend in data["lines"][0]


def test_unsupported_after_a_view_keeps_the_head(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = _run(monkeypatch, Forge(unsupported="pr_checks"), "--json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["witness"].endswith("@" + "c" * 40)


def test_unsupported_discovery_wins_over_the_no_pr_refusal(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forge = Forge(open_pr=None, unsupported="open_pr_for_head")
    result = _run(monkeypatch, forge)
    assert result.exit_code == 0
    assert "unsupported" in result.output


def test_a_host_refusal_exits_2(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.gh import GhHostRefusedError

    result = _run(monkeypatch, Forge(error="pr_view", exc=GhHostRefusedError("host not logged in")))
    assert result.exit_code == 2, result.output
    assert "host not logged in" in result.output


@pytest.mark.parametrize(
    "message",
    ["HTTP 404: Not Found (https://api.github.com/repos/o/r/pulls/7)", "HTTP 401: Bad credentials"],
)
def test_a_permanent_forge_failure_exits_2(
    repo: Path, monkeypatch: pytest.MonkeyPatch, message: str
) -> None:
    result = _run(monkeypatch, Forge(error="pr_view", exc=GhError(message)))
    assert result.exit_code == 2, result.output


def test_a_rate_limit_exits_75(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    exc = GhError("HTTP 403: API rate limit exceeded")
    assert _run(monkeypatch, Forge(error="pr_checks", exc=exc)).exit_code == 75


@pytest.mark.parametrize("op", ["open_pr_for_head", "pr_view", "pr_checks"])
def test_a_transient_forge_failure_exits_75(
    repo: Path, monkeypatch: pytest.MonkeyPatch, op: str
) -> None:
    result = _run(monkeypatch, Forge(error=op))
    assert result.exit_code == 75, result.output
    assert "502" in result.output


def test_declared_gates_come_first(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "ci.yaml").write_text("gate_checks: [ci-ok]\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "gates")
    forge = Forge(
        checks=[{"name": "ci-ok", "bucket": "pass"}, {"name": "advisory", "bucket": "fail"}],
        required=["advisory"],
    )
    result = _run(monkeypatch, forge)
    assert result.exit_code == 0, result.output
    assert "required_check_names" not in forge.ops


def test_a_malformed_ci_yaml_is_a_refusal(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "ci.yaml").write_text("gate_checks: [unclosed\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "bad gates")
    result = _run(monkeypatch, Forge())
    assert result.exit_code == 2, result.output
    assert "ci.yaml" in result.output


def test_the_pr_view_is_read_once_per_poll(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    forge = Forge()
    assert _run(monkeypatch, forge).exit_code == 0
    assert forge.ops.count("pr_view") == 1


def test_the_default_wait_is_default_wait(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.settle import poll

    seen: dict[str, Any] = {}
    real = poll.settle

    def spy(*args: Any, **kw: Any) -> Any:
        seen["wait"] = kw["wait"]
        return real(*args, **{**kw, "wait": 0})

    monkeypatch.setattr(poll, "settle", spy)
    monkeypatch.setattr("fr.commands.pr_cmd.client_for", lambda _root: Forge())
    result = runner.invoke(app, ["pr", "settle"])
    assert result.exit_code == 0, result.output
    assert seen["wait"] == poll.DEFAULT_WAIT
    help_text = runner.invoke(app, ["pr", "settle", "--help"]).output
    assert str(poll.WAIT_CEILING) in help_text


def test_target_does_not_import_the_commands_layer() -> None:
    import ast

    import fr.settle.target as target_mod

    tree = ast.parse(Path(target_mod.__file__).read_text())
    names = [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)] + [
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    ]
    assert not [m for m in names if m.startswith("fr.commands")], names


def test_required_checks_come_next(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    forge = Forge(
        checks=[{"name": "ci-ok", "bucket": "pass"}, {"name": "advisory", "bucket": "fail"}],
        required=["ci-ok"],
    )
    result = _run(monkeypatch, forge)
    assert result.exit_code == 0, result.output
    assert ("required_check_names", (REPO, "main")) in forge.calls


def test_with_no_gate_every_check_is_read_and_nothing_refuses(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forge = Forge(
        checks=[{"name": "ci-ok", "bucket": "pass"}, {"name": "advisory", "bucket": "fail"}]
    )
    result = _run(monkeypatch, forge)
    assert result.exit_code == 4, result.output
    assert "advisory" in result.output


def test_ci_none_gives_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_repo(tmp_path)  # no workflow: `fr services` says ci none
    git(root, "checkout", "-q", "-b", "feat/other")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.setattr("fr.commands.pr_cmd.origin_slug", lambda _root: REPO)
    monkeypatch.setattr("fr.commands.push_cmd.branch_runs", lambda _root: [])
    forge = Forge(checks=[])
    result = _run(monkeypatch, forge)
    assert result.exit_code == 0, result.output
    assert "ci (fix, default): none" in result.output
    assert "pr_checks" not in forge.ops


def test_a_conflicting_pr_exits_4(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    forge = Forge(checks=[])
    forge.view = {**forge.view, "mergeable": "CONFLICTING", "merge_state": "DIRTY"}
    result = _run(monkeypatch, forge)
    assert result.exit_code == 4
    assert "conflicting" in result.output and "unrunnable" in result.output
    assert "never rebase" in result.output


def test_a_pending_fix_concern_exits_75_at_the_end_of_the_wait(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = _run(monkeypatch, Forge(checks=[{"name": "ci-ok", "bucket": "pending"}]))
    assert result.exit_code == 75


def test_the_repo_setting_decides_the_modes(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    git(repo, "checkout", "-q", "main")
    land_on_main(repo, "git:\n  settle:\n    ci: report\n")
    git(repo, "checkout", "-q", "feat/other")
    result = _run(monkeypatch, Forge(checks=[{"name": "ci-ok", "bucket": "fail"}]))
    assert result.exit_code == 0, result.output
    assert "ci (report, repo): red" in result.output


def test_both_off_reads_nothing(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    git(repo, "checkout", "-q", "main")
    land_on_main(repo, "git:\n  settle:\n    conflicts: 'off'\n    ci: 'off'\n")
    git(repo, "checkout", "-q", "feat/other")
    forge = Forge()
    result = _run(monkeypatch, forge)
    assert result.exit_code == 0, result.output
    assert forge.calls == []


def test_a_wait_above_the_ceiling_is_refused(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fr.commands.pr_cmd.client_for", lambda _root: Forge())
    result = runner.invoke(app, ["pr", "settle", "--wait", "541"])
    assert result.exit_code == 2
    assert "540" in result.output


@pytest.mark.parametrize("wait", ["nan", "inf"])
def test_a_non_finite_wait_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch, wait: str
) -> None:
    forge = Forge()
    monkeypatch.setattr("fr.commands.pr_cmd.client_for", lambda _root: forge)
    result = runner.invoke(app, ["pr", "settle", "--wait", wait])
    assert result.exit_code == 2, result.output
    assert forge.calls == []


def test_json_prints_the_verdict(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run(monkeypatch, Forge(), "--json")
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["conflict_state"] == "clean" and data["ci_state"] == "green"
    assert data["exit_code"] == 0
    assert data["witness"] == f"fix/fix:clean/green@{'c' * 40}"


def test_a_debug_journal_decision_overrides_the_setting_in_the_verb(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry

    path = repo / ARTIFACT_ROOT / "journals" / "debug" / "2026-11-23-bug.md"
    path.parent.mkdir(parents=True)
    append_journal_entry(
        path,
        "2026-11-23-bug",
        JournalEntry(
            kind="decision",
            scope="debug",
            id="settle-ci",
            created="2026-11-23T10:00:00+00:00",
            title="report",
            body="the forge's runners are down",
        ),
    )
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "journal")
    forge = Forge(checks=[{"name": "ci-ok", "bucket": "fail"}])

    result = _run(monkeypatch, forge)

    assert result.exit_code == 0, result.output
    assert "ci (report, journal: the forge's runners are down): red" in result.output


def test_a_run_spec_settle_line_overrides_the_setting_in_the_verb(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = f"{ARTIFACT_ROOT}/specs/2026-11-23-x-design.md"
    (repo / spec).parent.mkdir(parents=True)
    (repo / spec).write_text(
        "# X\n\n## Verification\n\nsettle.conflicts: off — the base is frozen\n"
    )
    run = SimpleNamespace(pr=None, steps={"brainstorm": SimpleNamespace(emitted={"spec": spec})})
    monkeypatch.setattr("fr.commands.push_cmd.branch_runs", lambda _root: [run])
    forge = Forge(view={**Forge().view, "mergeable": "CONFLICTING", "merge_state": "DIRTY"})

    result = _run(monkeypatch, forge)

    assert "conflicts (off, spec: the base is frozen): off" in result.output


@pytest.mark.parametrize("cls", ["glab", "tea"])
def test_no_origin_slug_on_a_glab_or_tea_client_is_unsupported(
    repo: Path, monkeypatch: pytest.MonkeyPatch, cls: str
) -> None:
    """Review p2-r3: the backend is asked before an unparseable origin refuses."""
    from fr.real_glabclient import RealGlabClient
    from fr.real_teaclient import RealTeaClient

    client = RealGlabClient() if cls == "glab" else RealTeaClient()
    monkeypatch.setattr("fr.commands.pr_cmd.origin_slug", lambda _root: None)
    monkeypatch.setattr("fr.commands.pr_cmd.client_for", lambda _root: client)

    result = runner.invoke(app, ["pr", "settle", "--wait", "0"])

    assert result.exit_code == 0, result.output
    assert "unsupported" in result.output


def test_no_origin_slug_on_a_github_client_refuses(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("fr.commands.pr_cmd.origin_slug", lambda _root: None)

    result = _run(monkeypatch, Forge())

    assert result.exit_code == 2, result.output
    assert "cannot read the forge repository" in result.output


@pytest.mark.parametrize(
    ("forge", "code", "said"),
    [
        (Forge(open_pr=None), 2, "no open pull request"),
        (Forge(error="pr_view"), 75, "502"),
    ],
)
def test_json_refusals_and_holds_print_a_json_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch, forge: Forge, code: int, said: str
) -> None:
    """Review l-errors-r6: `--json` callers read every outcome from stdout."""
    result = _run(monkeypatch, forge, "--json")

    assert result.exit_code == code, result.output
    data = json.loads(result.stdout)
    assert data["exit_code"] == code
    assert said in data["error"]


def _debug_journal(repo: Path, slug: str, *decisions: tuple[str, str, str]) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry

    path = repo / ARTIFACT_ROOT / "journals" / "debug" / f"{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    for eid, title, body in decisions or (("note", "a note", "b"),):
        append_journal_entry(
            path,
            slug,
            JournalEntry(
                kind="decision", scope="debug", id=eid,
                created="2026-11-23T10:00:00+00:00", title=title, body=body,
            ),
        )  # fmt: skip
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", f"journal {slug}")


def test_no_debug_journal_is_the_normal_case_and_prints_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review l-errors-r2b: most branches add no debug journal; that says nothing."""
    result = _run(monkeypatch, Forge())

    assert result.exit_code == 0, result.output
    assert "settle:" not in result.output and "journal" not in result.output


def test_two_debug_journals_warn_and_the_setting_applies(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _debug_journal(repo, "2026-11-23-a")
    _debug_journal(repo, "2026-11-23-b", ("settle-ci", "off", "runners down"))

    result = _run(monkeypatch, Forge())

    assert result.exit_code == 0, result.output
    assert "2026-11-23-a" in result.output and "2026-11-23-b" in result.output
    assert "repo setting applies" in result.output
    assert "ci (fix, default): green" in result.output


def test_a_failed_journal_lookup_warns_and_the_setting_applies(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "fr.commands.push_cmd.branch_debug_journals",
        lambda _root: "this branch has no spec-driven run, and fr cannot read its debug journals",
    )

    result = _run(monkeypatch, Forge())

    assert result.exit_code == 0, result.output
    assert "cannot read its debug journals" in result.output
    assert "repo setting applies" in result.output


def test_a_journal_override_the_spec_outranks_is_named(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = f"{ARTIFACT_ROOT}/specs/2026-11-23-x-design.md"
    (repo / spec).parent.mkdir(parents=True)
    (repo / spec).write_text("# X\n\n## Verification\n\nstrategy: candidate\n")
    _debug_journal(repo, "2026-11-23-bug", ("settle-ci", "off", "runners down"))
    run = SimpleNamespace(pr=None, steps={"brainstorm": SimpleNamespace(emitted={"spec": spec})})
    monkeypatch.setattr("fr.commands.push_cmd.branch_runs", lambda _root: [run])

    result = _run(monkeypatch, Forge())

    assert result.exit_code == 0, result.output
    assert "settle-ci" in result.output and "not applied" in result.output
    assert "ci (fix, default): green" in result.output


def test_an_old_head_with_no_check_is_missing_and_exits_4(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r2: a head committed long ago, no check, not conflicting: `missing`."""
    import os
    import subprocess

    (repo / "old.txt").write_text("old\n")
    git(repo, "add", "-A")
    env = {**os.environ, "GIT_COMMITTER_DATE": "1700000000 +0000"}
    subprocess.run(["git", "commit", "-qm", "old"], cwd=repo, env=env, check=True)
    head = git(repo, "rev-parse", "HEAD").strip()
    forge = Forge(checks=[])
    forge.view = {**forge.view, "head_oid": head}

    result = _run(monkeypatch, forge)

    assert result.exit_code == 4, result.output
    assert "ci (fix, default): missing" in result.output


def test_a_bad_setting_on_the_default_ref_refuses_naming_the_key(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r3: `on` is no settle mode."""
    git(repo, "checkout", "-q", "main")
    land_on_main(repo, "git:\n  settle:\n    ci: 'on'\n")
    git(repo, "checkout", "-q", "feat/other")
    forge = Forge()

    result = _run(monkeypatch, forge)

    assert result.exit_code == 2, result.output
    assert "git.settle.ci" in result.output
    assert forge.calls == []


def test_a_run_spec_override_with_no_reason_refuses_naming_the_line(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = f"{ARTIFACT_ROOT}/specs/2026-11-23-x-design.md"
    (repo / spec).parent.mkdir(parents=True)
    (repo / spec).write_text("# X\n\n## Verification\n\nsettle.ci: report\n")
    run = SimpleNamespace(pr=None, steps={"brainstorm": SimpleNamespace(emitted={"spec": spec})})
    monkeypatch.setattr("fr.commands.push_cmd.branch_runs", lambda _root: [run])

    result = _run(monkeypatch, Forge())

    assert result.exit_code == 2, result.output
    assert "line 5" in result.output and "settle.ci: report" in result.output


@pytest.mark.parametrize("url", ["/srv/git/origin.git", "file:///srv/git/origin.git"])
def test_an_origin_that_names_no_forge_is_unsupported_with_no_client(
    repo: Path, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    """Spec R11 (amended): recorded, never refused, and no forge client is built."""

    def no_client(_root: Path) -> Any:
        raise AssertionError("no forge client may be built for a local origin")

    monkeypatch.setattr("fr.settle.read.origin_url", lambda _root: url)
    monkeypatch.setattr("fr.commands.pr_cmd.client_for", no_client)

    result = runner.invoke(app, ["pr", "settle", "--wait", "0", "--json"])

    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert (data["conflict_state"], data["ci_state"]) == ("unsupported", "unsupported")
    assert "names no forge" in data["lines"][0]


# --- the exit-75 cap (spec 2026-11-29-batch-ci-evidence-truth R11-R13) ---

_T0 = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
_PENDING = [{"name": "ci-ok", "bucket": "pending"}]


def _at(monkeypatch: pytest.MonkeyPatch, minutes: float) -> None:
    monkeypatch.setattr("fr.commands.pr_cmd._settle_now", lambda: _T0 + timedelta(minutes=minutes))


def _cache() -> Path:
    return Path.home() / ".cache" / "fr" / "settle" / "derio-net--sandbox.json"


def _view(head: str) -> dict[str, Any]:
    return {
        "state": "OPEN",
        "head_oid": head,
        "base_ref": "main",
        "mergeable": "MERGEABLE",
        "merge_state": "CLEAN",
    }


def test_the_first_pending_verdict_exits_75_and_records_the_head(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 0)
    assert _run(monkeypatch, Forge(checks=_PENDING)).exit_code == 75
    entry = json.loads(_cache().read_text())["feat/other"]
    assert entry == {"head": "c" * 40, "since": _T0.isoformat()}


def test_a_head_pending_past_the_cap_exits_2_and_keeps_exiting_2(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 0)
    assert _run(monkeypatch, Forge(checks=_PENDING)).exit_code == 75
    _at(monkeypatch, 30)
    assert _run(monkeypatch, Forge(checks=_PENDING)).exit_code == 75
    _at(monkeypatch, 46)
    result = _run(monkeypatch, Forge(checks=_PENDING))
    assert result.exit_code == 2, result.output
    out = " ".join(result.output.split())
    assert f"pending for 46 minutes on {'c' * 40}" in out
    assert "ci pending" in out
    assert "stop and report the PR blocked" in out
    assert json.loads(_cache().read_text())["feat/other"]["since"] == _T0.isoformat()
    _at(monkeypatch, 50)
    assert _run(monkeypatch, Forge(checks=_PENDING)).exit_code == 2


def test_the_cap_message_reaches_a_json_caller(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _at(monkeypatch, 0)
    _run(monkeypatch, Forge(checks=_PENDING), "--json")
    _at(monkeypatch, 46)
    result = _run(monkeypatch, Forge(checks=_PENDING), "--json")
    assert result.exit_code == 2
    payload = json.loads(result.stdout.splitlines()[0])
    assert payload["exit_code"] == 2 and "pending for 46 minutes" in payload["error"]


def test_a_new_head_restarts_the_count(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _at(monkeypatch, 0)
    _run(monkeypatch, Forge(checks=_PENDING))
    _at(monkeypatch, 60)
    assert _run(monkeypatch, Forge(checks=_PENDING, view=_view("d" * 40))).exit_code == 75
    assert json.loads(_cache().read_text())["feat/other"]["head"] == "d" * 40


@pytest.mark.parametrize(
    ("checks", "code"),
    [([{"name": "ci-ok", "bucket": "pass"}], 0), ([{"name": "ci-ok", "bucket": "fail"}], 4)],
)
def test_a_settled_or_failing_verdict_clears_the_record(
    repo: Path, monkeypatch: pytest.MonkeyPatch, checks: list[dict[str, Any]], code: int
) -> None:
    _at(monkeypatch, 0)
    _run(monkeypatch, Forge(checks=_PENDING))
    _at(monkeypatch, 60)
    assert _run(monkeypatch, Forge(checks=checks)).exit_code == code
    assert "feat/other" not in json.loads(_cache().read_text())
    _at(monkeypatch, 61)
    assert _run(monkeypatch, Forge(checks=_PENDING)).exit_code == 75


def test_a_transient_forge_failure_leaves_the_record(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _at(monkeypatch, 0)
    _run(monkeypatch, Forge(checks=_PENDING))
    before = _cache().read_text()
    _at(monkeypatch, 60)
    assert _run(monkeypatch, Forge(error="pr_checks")).exit_code == 75
    assert _cache().read_text() == before


def test_exactly_45_minutes_pending_still_exits_75(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-tests-r3 (a): R11's cap fires only MORE than 45 minutes after the first."""
    _at(monkeypatch, 0)
    assert _run(monkeypatch, Forge(checks=_PENDING)).exit_code == 75
    _at(monkeypatch, 45)
    assert _run(monkeypatch, Forge(checks=_PENDING)).exit_code == 75
    _at(monkeypatch, 45 + 1 / 60)
    assert _run(monkeypatch, Forge(checks=_PENDING)).exit_code == 2


@pytest.mark.parametrize(
    "refusal",
    ["settle", "settings"],
)
def test_a_refused_settle_leaves_the_cache_bytes_unchanged(
    repo: Path, monkeypatch: pytest.MonkeyPatch, refusal: str
) -> None:
    """Lens l-tests-r3 (b): an exit-2 refusal neither records nor clears a pending."""
    from fr.settings import SettingsError
    from fr.settle.model import SettleRefused

    _at(monkeypatch, 0)
    _run(monkeypatch, Forge(checks=_PENDING))
    before = _cache().read_bytes()
    exc = SettleRefused("refused here") if refusal == "settle" else SettingsError("bad settings")

    def refuse(*_a: Any, **_k: Any) -> Any:
        raise exc

    monkeypatch.setattr("fr.settle.read.read_verdict", refuse)
    _at(monkeypatch, 60)
    result = _run(monkeypatch, Forge(checks=_PENDING))

    assert result.exit_code == 2, result.output
    assert _cache().read_bytes() == before


@pytest.mark.parametrize(
    ("checks", "named"),
    [
        ([{"name": "ci-ok", "bucket": "pass"}], ["conflicts unknown"]),
        (_PENDING, ["conflicts unknown", "ci pending"]),
    ],
    ids=["conflicts", "both"],
)
def test_a_cap_on_pending_conflicts_names_them(
    repo: Path, monkeypatch: pytest.MonkeyPatch, checks: list[dict[str, Any]], named: list[str]
) -> None:
    """Lens l-tests-r3 (c): the cap names every pending concern, conflicts included."""
    view = {**_view("c" * 40), "mergeable": "UNKNOWN", "merge_state": "UNKNOWN"}
    _at(monkeypatch, 0)
    assert _run(monkeypatch, Forge(checks=checks, view=view)).exit_code == 75
    _at(monkeypatch, 46)
    result = _run(monkeypatch, Forge(checks=checks, view=view))

    assert result.exit_code == 2, result.output
    out = " ".join(result.output.split())
    for concern in named:
        assert concern in out, out


def test_fix_rules_say_the_cap_is_no_fix_round() -> None:
    from fr.settle.instructions import FIX_RULES

    assert (
        "on exit 2 after 45 minutes pending, stop and report the PR blocked on what it names; "
        "it is not a fix round"
    ) in FIX_RULES
