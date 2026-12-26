"""The `run` kind's 10 -> 11 migration: `RunState.issue` and `RunState.pr`
(spec 2026-11-04-repo-feature-settings R12, R14).

Stamp-only, following 9 -> 10 (`fr.artifacts.run_fr_version`): an old cursor
gets neither field, which reads as "no issue recorded" (the without-issue
commit template applies) and "no PR opened through `fr pr create`". A body that
does not read as v10 under the live model is refused and left byte-identical;
a body already wholly v11 (the crash window) lets the runner finish the stamp.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts import MIGRATIONS, run_migrations
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS, read_version
from fr.artifacts.structure import validate_run
from fr.run.model import RunState, load_run_state, parse_run_state

from tests.unit.test_run_cli import _CLI_ONLY_SHAPE, _invoke, _repo, _write_shape

V10 = (
    "schema_version: 10\nrun: r1\nworkflow: fr-goal@1\nbranch: b\n"
    "started: '2026-11-07T00:00:00Z'\ncursor: implement\n"
    "steps:\n"
    "  implement:\n"
    "    state: running\n"
    "    units:\n"
    "      phase/1/implement-phase:\n"
    "        state: done\n"
    "        attempts:\n"
    "        - dispatched: '2026-11-07T00:01:00Z'\n"
    "          agent: a1\n"
    "          agent_type: super-fr:fr-phase-executor\n"
    "          harness: claude-code\n"
    "          model: claude-opus-5\n"
    "          tier: hard\n"
    "          returned: '2026-11-07T00:30:00Z'\n"
    "          outcome: done\n"
    "fr_version: 6.1.0\n"
)


def _seed(root: Path, text: str) -> Path:
    path = root / ARTIFACT_ROOT / "runs" / "r1.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_the_run_kind_reached_version_eleven() -> None:
    assert ARTIFACT_KINDS["run"].current_version >= 11


def test_the_hop_is_registered_and_moves_ten_to_eleven() -> None:
    chain = MIGRATIONS.chain("run", 10)
    assert [(m.from_version, m.to_version) for m in chain] == [
        (v, v + 1) for v in range(10, ARTIFACT_KINDS["run"].current_version)
    ]


def test_a_v10_cursor_is_stamped_eleven_and_its_body_is_untouched(tmp_path: Path) -> None:
    assert parse_run_state(V10).fr_version == "6.1.0"  # the fixture is a real v10 body
    cursor = _seed(tmp_path, V10)

    report = run_migrations(tmp_path, dry_run=False)

    assert report.failed == (), report.failed
    assert read_version("run", cursor) == ARTIFACT_KINDS["run"].current_version
    assert cursor.read_text() == V10.replace(
        "schema_version: 10", f"schema_version: {ARTIFACT_KINDS['run'].current_version}"
    )
    state = parse_run_state(cursor.read_text())
    assert state.issue is None and state.pr is None, "an old run records neither"


def test_a_cursor_that_does_not_read_as_v10_is_refused_byte_identical(tmp_path: Path) -> None:
    broken = V10 + "nonsense_key: 1\n"
    cursor = _seed(tmp_path, broken)

    report = run_migrations(tmp_path, dry_run=False)

    assert [f.path for f in report.failed] == [cursor]
    assert "version-10" in report.failed[0].error
    assert cursor.read_bytes() == broken.encode()


def test_a_body_already_wholly_v11_lets_the_runner_finish_the_stamp(tmp_path: Path) -> None:
    text = V10 + "issue: 123\n"
    cursor = _seed(tmp_path, text)

    report = run_migrations(tmp_path, dry_run=False)

    assert report.failed == (), report.failed
    assert read_version("run", cursor) == ARTIFACT_KINDS["run"].current_version
    assert parse_run_state(cursor.read_text()).issue == 123


def test_issue_and_pr_round_trip_on_the_model() -> None:
    state = parse_run_state(
        V10.replace("schema_version: 10", "schema_version: 11")
        + "issue: 123\npr: https://example.com/o/r/pull/7\n"
    )
    assert state.issue == 123
    assert state.pr == "https://example.com/o/r/pull/7"
    again = RunState.model_validate(state.model_dump())
    assert again == state


def test_a_v11_cursor_passes_the_structure_validator(tmp_path: Path) -> None:
    cursor = _seed(tmp_path, V10.replace("schema_version: 10", "schema_version: 11") + "issue: 5\n")
    assert validate_run(cursor) == []


@pytest.fixture
def issue_forge(monkeypatch: pytest.MonkeyPatch):
    from tests.unit.fakes import FakeGhClient

    client = FakeGhClient()
    client.add_issue("acme/widgets", 123)
    monkeypatch.setattr("fr.triage.collect.read_config_lenient", lambda *_: (None, ()))
    monkeypatch.setattr("fr._hosts.origin_slug", lambda _: "acme/widgets")
    monkeypatch.setattr("fr.hostclient.client_for", lambda _: client)
    return client


@pytest.mark.parametrize("trusted", [True, False])
def test_plain_forge_still_checks_author_of_valid_index(issue_forge, trusted: bool) -> None:
    from fr.epic.guards import admission_refusal
    from fr.ghclient import UnsupportedBatchOps, require_closable

    from tests.unit.fakes import valid_epic_index

    class Plain(UnsupportedBatchOps):
        def authenticated_login(self) -> str:
            return "operator"

        def admission_issue(self, repo: str, number: int):
            return issue_forge.view_issue_record(repo, number)

    repo = "acme/widgets"
    issue_forge.issues[repo, 123].body = valid_epic_index()
    if not trusted:
        issue_forge.issue_authors[repo, 123] = "outsider"
    client = Plain()
    require_closable(client, repo, 123)
    why = admission_refusal(client, repo, 123)
    if trusted:
        assert "trusted epic index" in why and "select a child" in why
    else:
        assert not why


@pytest.mark.parametrize("cause", ["rules", "tip", "forge", "raw"])
def test_a_failed_read_of_the_trust_configuration_names_its_file_and_cause(
    issue_forge, monkeypatch: pytest.MonkeyPatch, cause: str
) -> None:
    """l-errors-r1: the issue and its index were read, so the refusal does not blame them; it
    carries what the failed read said, with no credential in it."""
    from fr.config.protection import ProtectionReadError, UncheckedTipError
    from fr.epic.guards import admission_refusal
    from fr.triage.errors import ForgeError

    from tests.unit.fakes import FakeGhError, valid_epic_index

    kinds = {
        "rules": ProtectionReadError,
        "tip": UncheckedTipError,
        "forge": ForgeError,
        "raw": FakeGhError,
    }

    def down(*_: object) -> None:
        raise kinds[cause]("HTTP 502 from https://me:hunter2@example.invalid/x")

    monkeypatch.setattr("fr.triage.collect.read_config_lenient", down)
    issue_forge.issues["acme/widgets", 123].body = valid_epic_index()
    why = admission_refusal(issue_forge, "acme/widgets", 123)
    assert why.startswith("acme/widgets#123: cannot read .fr/triage.yaml for epic author trust: ")
    assert "HTTP 502" in why and "hunter2" not in why


def test_a_refusal_of_the_trust_configuration_keeps_its_own_words(
    issue_forge, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A host fr will not call says so itself, and a branch's refusal shows no credential."""
    from fr.config.protection import ProtectionError
    from fr.epic.guards import admission_refusal
    from fr.gh import GhHostRefusedError

    from tests.unit.fakes import valid_epic_index

    issue_forge.issues["acme/widgets", 123].body = valid_epic_index()
    raised: list[Exception] = []

    def refuse(*_: object) -> None:
        raise raised[-1]

    monkeypatch.setattr("fr.triage.collect.read_config_lenient", refuse)
    raised.append(GhHostRefusedError("gh is not logged into git.example.invalid"))
    why = admission_refusal(issue_forge, "acme/widgets", 123)
    assert why == "acme/widgets#123: gh is not logged into git.example.invalid"
    raised.append(ProtectionError("fr-config of https://me:hunter2@example.invalid/x is open"))
    why = admission_refusal(issue_forge, "acme/widgets", 123)
    assert "cannot use .fr/triage.yaml" in why and "is open" in why and "hunter2" not in why


@pytest.mark.parametrize("case", ["children", "index", "failed", "incomplete"])
def test_parent_or_unknown_issue_refuses_start_before_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, issue_forge, case: str
) -> None:
    from fr.issue_relations import QualifiedIssue

    from tests.unit.fakes import valid_epic_index

    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "cli-only", _CLI_ONLY_SHAPE)
    target = QualifiedIssue("acme/widgets", 123)
    if case == "children":
        issue_forge.add_issue(target.repo, 1191, state="CLOSED", parent=target)
    elif case == "index":
        issue_forge.issues[target.repo, 123].body = valid_epic_index()
    elif case == "incomplete":
        monkeypatch.setattr(issue_forge, "view_issue_record", lambda *_: {"number": 123})
    else:
        issue_forge.issues.clear()
    monkeypatch.setattr(
        "fr.commands.run_cmd.ensure_run_workspace", lambda *_a, **_kw: pytest.fail("provisioned")
    )
    result = _invoke(repo, shipped, ["run", "start", "cli-only", "--branch", "b", "--issue", "123"])
    assert result.exit_code == 2 and "#123" in result.output, result.output
    if case in {"children", "index"}:
        assert ("#1191" if case == "children" else "index") in result.output
        assert "child" in result.output


@pytest.mark.parametrize("outsider", [False, True])
def test_fr_run_start_records_the_issue(tmp_path: Path, issue_forge, outsider: bool) -> None:
    if outsider:
        from tests.unit.fakes import valid_epic_index

        issue_forge.issues["acme/widgets", 123].body = valid_epic_index()
        issue_forge.issue_authors["acme/widgets", 123] = "outsider"
    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "cli-only", _CLI_ONLY_SHAPE)

    result = _invoke(
        repo,
        shipped,
        ["run", "start", "cli-only", "--branch", "b", "--run-id", "r1", "--issue", "123"],
    )

    assert result.exit_code == 0, result.output
    state = load_run_state(repo, "r1")
    assert state.issue == 123
    assert state.schema_version == ARTIFACT_KINDS["run"].current_version


def test_fr_run_start_without_issue_records_none(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "cli-only", _CLI_ONLY_SHAPE)

    result = _invoke(repo, shipped, ["run", "start", "cli-only", "--branch", "b", "--run-id", "r1"])

    assert result.exit_code == 0, result.output
    assert load_run_state(repo, "r1").issue is None


def test_fr_run_start_refuses_a_non_positive_issue(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "cli-only", _CLI_ONLY_SHAPE)

    result = _invoke(
        repo,
        shipped,
        ["run", "start", "cli-only", "--branch", "b", "--run-id", "r1", "--issue", "0"],
    )

    assert result.exit_code == 2, result.output
