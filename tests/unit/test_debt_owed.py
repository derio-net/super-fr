"""Discharging owed actions and the Owed section's journal source (spec
2026-10-11-debt-engine §E Discharge, R23, R24)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, REPO, space_for
from fr.cli import app
from fr.debt.engine import compute, journal_owed
from fr.journal.model import (
    JournalEntry,
    append_journal_entry,
    archived_journal_path,
    journal_path,
    open_owed_ids,
    owed_body,
    parse_journal,
    resolution_entry,
)
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import write_matrix_fragments
from tests.unit.config_paths import profiles_file
from tests.unit.fakes import FakeGhClient, FakeGhError
from tests.unit.settings_repo import feature_id_of, feature_path
from tests.unit.test_debt_engine import NOW, FakeForge
from tests.unit.test_merge_evidence import _add_remote, _init

SLUG = "2026-10-11-widget"
OWN = "acme/widgets"
KEY = f"spec:{SLUG}#step4"

runner = CliRunner()


def _owed(eid: str = "test-plan-step-4", key: str = KEY, scope: str = "spec") -> JournalEntry:
    return JournalEntry(
        kind="owed",
        scope=scope,  # type: ignore[arg-type]
        id=eid,
        created="2026-10-11T10:00:00+00:00",
        title="Test Plan step 4 owed",
        body=owed_body(what="walk it", why="needs main", how="resolve it", key=key),
    )


def _filed(owed: JournalEntry, ref: str) -> JournalEntry:
    return resolution_entry(
        target=owed,
        scope=owed.scope,
        taken={owed.id},
        created="2026-10-11T11:00:00+00:00",
        state="open",
        body="filed",
        filed_as=ref,
    )


def _slug(root: Path) -> str:
    """The spec of these tests: the dated slug under `repo`, else the feature's own id."""
    return SLUG if space_for(root).placement == REPO else feature_id_of("x")


def _journal(root: Path, entries: list[JournalEntry], *, archived: bool = False) -> Path:
    if (slug := _slug(root)) != SLUG:
        directory = space_for(root).root / feature_path("x")
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "feature.yaml").write_text("fr_schema: 1\nbranch: feat/x\n")
        (directory / "spec.md").write_text("# X\n")
    path = (archived_journal_path if archived else journal_path)(root, "spec", slug)
    for e in entries:
        append_journal_entry(path, slug, e)
    return path


class OwnedGh(FakeGhClient):
    """A forge double that serves one issue by number, authored by `me`. A listing
    of open issues raises: closing reads the one issue it was filed as (R14)."""

    author = "me"

    def viewer_login(self) -> str:
        return "me"

    def list_issues(self, repo, state, limit, fields=None, labels=None):  # noqa: ANN001, ANN201
        raise AssertionError("closing an owed issue must not list issues")

    def view_issue_record(self, repo: str, number: int) -> dict:
        """Only the fields `ISSUE_VIEW_FIELDS` asks for, as the real clients answer."""
        from fr.gh import ISSUE_VIEW_FIELDS

        self.calls.append(("view_issue_record", {"repo": repo, "number": number}))
        i = self.issues[(repo, number)]
        record = {
            "number": number,
            "body": i.body,
            "labels": [{"name": x} for x in sorted(i.labels)],
            "author": {"login": self.author},
            "state": i.state,
        }
        return {f: record[f] for f in ISSUE_VIEW_FIELDS.split(",") if f in record}


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=fr-test", "-c", "user.email=fr-test@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


def _repo(tmp_path: Path, *, branch: str | None = None) -> Path:
    """A repo whose HEAD is `main`, the local branch of `origin/main` (the
    default ref, R3), unless `branch` checks out a feature branch."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "remote", "add", "origin", f"https://github.com/{OWN}.git")
    (tmp_path / "docs/acceptance").mkdir(parents=True)
    write_matrix_fragments(tmp_path, "schema_version: 5\norg: acme\nrepo: widgets\nrows: []\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "init")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    if branch is not None:
        _git(tmp_path, "checkout", "-q", "-b", branch)
    return tmp_path


def _resolve(monkeypatch: pytest.MonkeyPatch, root: Path, gh: FakeGhClient, *extra: str):  # noqa: ANN202
    from fr.commands import journal_cmd

    monkeypatch.setattr(journal_cmd, "_make_gh_client", lambda: gh)
    monkeypatch.setattr("fr.hostclient.client_for", lambda _: gh)
    monkeypatch.chdir(root)
    return runner.invoke(
        app,
        [
            "journal",
            "resolve",
            "--scope",
            "spec",
            "--slug",
            _slug(root),
            "--id",
            "test-plan-step-4",
            "--state",
            "fixed",
            "--note",
            "walked live: issue #9 renamed",
            *extra,
        ],
    )


def _calls(gh: FakeGhClient, name: str) -> list[dict]:
    return [kw for n, kw in gh.calls if n == name]


# --- R24: discharge -------------------------------------------------------


def _owned_issue(gh: FakeGhClient, *, labels: set[str] | None = None, body: str | None = None):  # noqa: ANN202
    gh.add_issue(
        OWN,
        12,
        labels={"fr:owed"} if labels is None else labels,
        body=f"Owed: walk it\n\n<!-- fr-owed:{KEY} -->" if body is None else body,
    )


@pytest.mark.parametrize("archived", [False, True], ids=["live", "archived"])
def test_resolve_discharges_an_owed_entry_and_closes_its_issue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, archived: bool
) -> None:
    root = _repo(tmp_path)
    owed = _owed()
    path = _journal(root, [owed, _filed(owed, f"{OWN}#12")], archived=archived)
    gh = OwnedGh()
    _owned_issue(gh)
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert open_owed_ids(parse_journal(path.read_text())) == []
    (comment,) = _calls(gh, "comment_issue")
    assert comment["repo"] == OWN and comment["number"] == 12
    assert "walked live: issue #9 renamed" in comment["body"]
    (close,) = _calls(gh, "edit_issue_state")
    assert close["number"] == 12 and close["state"] == "CLOSED"
    assert gh.issues[(OWN, 12)].state == "CLOSED"
    assert "close it yourself" not in res.output


def test_p3_r5_comments_off_closes_the_owed_issue_with_no_comment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R9: under `forge.comments: off` the discharge closes the issue silently."""
    from tests.unit.settings_repo import git

    root = _repo(tmp_path)
    (root / ".fr").mkdir()
    (root / ".fr/settings.yaml").write_text("forge:\n  comments: 'off'\n")
    git(root, "add", ".fr/settings.yaml")
    git(root, "commit", "-qm", "quiet")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")  # as a push leaves it
    git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    owed = _owed()
    _journal(root, [owed, _filed(owed, f"{OWN}#12")])
    gh = OwnedGh()
    _owned_issue(gh)
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert _calls(gh, "comment_issue") == []
    (close,) = _calls(gh, "edit_issue_state")
    assert close["number"] == 12 and close["state"] == "CLOSED"


@pytest.mark.parametrize("failed", [False, True])
def test_no_comment_or_close_advice_on_a_blocked_discharge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failed: bool
) -> None:
    from fr.issue_relations import QualifiedIssue

    root = _repo(tmp_path)
    owed = _owed()
    _journal(root, [owed, _filed(owed, f"{OWN}#12")])
    gh = OwnedGh()
    _owned_issue(gh)
    gh.add_issue(OWN, 1191, parent=QualifiedIssue(OWN, 12))
    if failed:

        def down(*args: object) -> None:
            raise FakeGhError("incomplete read")

        monkeypatch.setattr(gh, "list_sub_issues", down)
    result = _resolve(monkeypatch, root, gh)
    assert result.exit_code == 0 and gh.attempted_mutations == 0
    assert ("incomplete read" if failed else "#1191") in result.output
    assert "issue close" not in result.output and "close it yourself" not in result.output


def test_an_unreachable_forge_prints_the_close_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    owed = _owed()
    path = _journal(root, [owed, _filed(owed, f"{OWN}#12")])

    class Down(OwnedGh):
        def comment_issue(self, repo: str, number: int, body: str) -> None:
            raise FakeGhError("network down")

    down = Down()
    _owned_issue(down)
    res = _resolve(monkeypatch, root, down)
    assert res.exit_code == 0, res.output
    assert open_owed_ids(parse_journal(path.read_text())) == [], "the discharge is recorded"
    assert "close it yourself" in res.output
    assert "12" in res.output and "close" in res.output


def test_tracking_none_neither_prints_a_close_command_nor_asks_the_forge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    (root / ".devcontainer").mkdir()
    profiles_file(root).write_text(
        "schema_version: 2\nprofiles:\n  dev:\n    purpose: x\ntracking: {type: none}\n"
    )
    owed = _owed()
    _journal(root, [owed, _filed(owed, f"{OWN}#12")])
    gh = OwnedGh()
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert gh.calls == []
    assert "close it yourself" not in res.output and "issue close" not in res.output


def test_an_unfiled_owed_entry_discharges_without_the_forge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    path = _journal(root, [_owed()])
    gh = OwnedGh()
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert gh.calls == []
    assert open_owed_ids(parse_journal(path.read_text())) == []


def test_an_owed_entry_resolves_only_to_fixed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import journal_cmd

    root = _repo(tmp_path)
    _journal(root, [_owed()])
    monkeypatch.setattr(journal_cmd, "_make_gh_client", lambda: FakeGhClient())
    monkeypatch.chdir(root)
    res = runner.invoke(
        app,
        [
            "journal",
            "resolve",
            "--scope",
            "spec",
            "--slug",
            SLUG,
            "--id",
            "test-plan-step-4",
            "--state",
            "refuted",
            "--note",
            "n",
        ],
    )
    assert res.exit_code == 2, res.output


# --- R23: the Owed section's journal source -------------------------------


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    r = _init(tmp_path / "r")
    _add_remote(r, tmp_path / "o.git")
    return r


def test_debt_lists_open_owed_entries_from_live_and_archived_journals_once(
    git_repo: Path,
) -> None:
    live = _owed()
    archived_key = "plan:2026-09-01-old#p3"
    _journal(git_repo, [live, _filed(live, f"{OWN}#12")])
    old = archived_journal_path(git_repo, "plan", "2026-09-01-old")
    append_journal_entry(old, "2026-09-01-old", _owed("manual-phase-3", archived_key, "plan"))
    issues = [
        {"ref": f"{OWN}#12", "title": "Owed: x", "body": f"x\n<!-- fr-owed:{KEY} -->"},
    ]
    report = compute(git_repo, forge=FakeForge(issues=issues), now=NOW, stale_days=14)
    owed = {o.key: o for o in report.owed}
    assert set(owed) == {KEY, archived_key}
    assert owed[KEY].source == "journal"
    assert owed[KEY].ref == f"{OWN}#12"
    assert owed[archived_key].source == "journal"
    assert report.owed_counted() == 2


def test_a_discharged_owed_entry_drops_out_even_while_its_issue_is_open(
    git_repo: Path,
) -> None:
    owed = _owed()
    filed = _filed(owed, f"{OWN}#12")
    fixed = resolution_entry(
        target=owed,
        scope="spec",
        taken={owed.id, filed.id},
        created="2026-10-11T12:00:00+00:00",
        state="fixed",
        body="walked",
    )
    _journal(git_repo, [owed, filed, fixed])
    issues = [{"ref": f"{OWN}#12", "title": "Owed: x", "body": f"<!-- fr-owed:{KEY} -->"}]
    report = compute(git_repo, forge=FakeForge(issues=issues), now=NOW, stale_days=14)
    assert [o.key for o in report.owed] == []


def test_journal_owed_reads_an_unparseable_journal_as_nothing(tmp_path: Path) -> None:
    path = journal_path(tmp_path, "spec", "bad")
    path.parent.mkdir(parents=True)
    path.write_text("<!-- fr:journal kind=owed scope=spec id=x created=c state=open -->\n")
    items, discharged, unreadable = journal_owed(tmp_path)
    assert items == [] and discharged == set()
    assert unreadable == [f"{ARTIFACT_ROOT}/journals/specs/bad.md"]


@pytest.mark.parametrize(
    "ref",
    [
        "mallory/elsewhere#12",
        "https://github.com/mallory/elsewhere/issues/12",
        "https://evil.example/acme/widgets/issues/12",
    ],
    ids=["other-repo", "other-repo-url", "other-host-url"],
)
def test_a_foreign_filed_as_is_never_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ref: str
) -> None:
    root = _repo(tmp_path)
    owed = _owed()
    path = _journal(root, [owed, _filed(owed, ref)])
    gh = OwnedGh()
    gh.add_issue("mallory/elsewhere", 12, labels={"fr:owed"}, body=f"<!-- fr-owed:{KEY} -->")
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert open_owed_ids(parse_journal(path.read_text())) == [], "the discharge is recorded"
    assert _calls(gh, "comment_issue") == [] and _calls(gh, "edit_issue_state") == []
    assert "not closing" in res.output and "not this repo" in res.output


@pytest.mark.parametrize(
    ("labels", "body"),
    [
        ({"fr:owed"}, "no marker here"),
        ({"fr:owed"}, "<!-- fr-owed:spec:other#step1 -->"),
        (set(), None),
    ],
    ids=["no-marker", "other-key", "no-label"],
)
def test_a_same_repo_issue_without_the_entry_marker_or_label_is_not_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, labels: set[str], body: str | None
) -> None:
    root = _repo(tmp_path)
    owed = _owed()
    _journal(root, [owed, _filed(owed, f"{OWN}#12")])
    gh = OwnedGh()
    _owned_issue(gh, labels=labels, body=body)
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert _calls(gh, "comment_issue") == [] and _calls(gh, "edit_issue_state") == []
    assert "not closing" in res.output
    assert gh.issues[(OWN, 12)].state == "OPEN"


def test_a_short_ref_resolves_against_this_repo_and_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    owed = _owed()
    _journal(root, [owed, _filed(owed, "#12")])
    gh = OwnedGh()
    _owned_issue(gh)
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert gh.issues[(OWN, 12)].state == "CLOSED"


def test_a_matrix_naming_another_repo_closes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    write_matrix_fragments(root, "schema_version: 5\norg: mallory\nrepo: x\nrows: []\n")
    owed = _owed()
    _journal(root, [owed, _filed(owed, "#12")])
    gh = OwnedGh()
    _owned_issue(gh)
    gh.add_issue("mallory/x", 12, labels={"fr:owed"}, body=f"<!-- fr-owed:{KEY} -->")
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert _calls(gh, "comment_issue") == [] and _calls(gh, "edit_issue_state") == []
    assert "mallory/x" in res.output and "not closing" in res.output


def test_an_issue_another_account_wrote_is_not_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Theirs(OwnedGh):
        def viewer_login(self) -> str:
            return "someone-else"

    root = _repo(tmp_path)
    owed = _owed()
    _journal(root, [owed, _filed(owed, f"{OWN}#12")])
    gh = Theirs()
    _owned_issue(gh)
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert _calls(gh, "edit_issue_state") == []


def test_a_step_record_resolves_cannot_discharge_an_owed_entry(tmp_path: Path) -> None:
    from fr.record import apply as engine
    from fr.record.model import Resolution, StepRecord

    root = _repo(tmp_path)
    path = _journal(root, [_owed()])
    with pytest.raises(engine.RecordRefusedError, match="fr journal resolve"):
        engine.apply_record(
            root,
            None,
            StepRecord(resolves=(Resolution(id="test-plan-step-4", state="fixed", body="x"),)),
            target=engine.RecordTarget(journal_scope="spec", journal_slug=SLUG, journal_file=path),
        )


# --- R14: closing reads the one issue -----------------------------------------


def _resolve_with(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, gh: OwnedGh):  # noqa: ANN202
    root = _repo(tmp_path)
    owed = _owed()
    _journal(root, [owed, _filed(owed, f"{OWN}#12")])
    return _resolve(monkeypatch, root, gh)


def test_closing_reads_the_one_issue_never_a_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gh = OwnedGh()
    _owned_issue(gh)
    res = _resolve_with(monkeypatch, tmp_path, gh)
    assert res.exit_code == 0, res.output
    assert [kw for n, kw in gh.calls if n == "view_issue_record"] == [{"repo": OWN, "number": 12}]
    (close,) = _calls(gh, "edit_issue_state")
    assert close["state"] == "CLOSED"


def test_an_issue_that_is_closed_is_not_closed_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gh = OwnedGh()
    _owned_issue(gh)
    gh.issues[(OWN, 12)].state = "CLOSED"
    res = _resolve_with(monkeypatch, tmp_path, gh)
    assert res.exit_code == 0, res.output
    assert _calls(gh, "edit_issue_state") == [] and _calls(gh, "comment_issue") == []
    assert "issue close" not in res.output


def test_another_authors_issue_is_not_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gh = OwnedGh()
    gh.author = "mallory"
    _owned_issue(gh)
    res = _resolve_with(monkeypatch, tmp_path, gh)
    assert res.exit_code == 0, res.output
    assert _calls(gh, "edit_issue_state") == [] and "not closing" in res.output


def test_a_pr_authors_login_s_issue_is_not_closed_either(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """2026-12-batch-forge-writes R7: `fr journal resolve` keeps trusting only the account it
    runs as, whatever the repo's pr_authors list."""
    gh = OwnedGh()
    gh.author = "fr-two"
    gh.remote_tree[(OWN, ".fr/triage.yaml")] = "pr_authors: [fr-two]\n"
    _owned_issue(gh)
    res = _resolve_with(monkeypatch, tmp_path, gh)
    assert res.exit_code == 0, res.output
    assert _calls(gh, "edit_issue_state") == [] and "not closing" in res.output


def test_a_wrong_marker_is_not_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gh = OwnedGh()
    _owned_issue(gh, body="Owed: x\n\n<!-- fr-owed:spec:other#step9 -->")
    res = _resolve_with(monkeypatch, tmp_path, gh)
    assert res.exit_code == 0, res.output
    assert _calls(gh, "edit_issue_state") == [] and "not closing" in res.output


# --- R1-R3: off the default branch, resolve closes nothing -------------------


def _leaf() -> FakeGhClient:
    gh = FakeGhClient()
    gh.add_issue(OWN, 12)
    return gh


@pytest.mark.parametrize("unknown", [False, True])
def test_discharge_line_references_a_parent_or_unreadable_issue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unknown: bool
) -> None:
    from fr.issue_relations import QualifiedIssue
    from fr.record.pr_body import closing_refs

    root = _repo(tmp_path, branch="feat/x")
    owed = _owed()
    _journal(root, [owed, _filed(owed, "#12")])
    gh = FakeGhClient() if unknown else _leaf()
    gh.add_issue(OWN, 1191, parent=QualifiedIssue(OWN, 12))
    result = _resolve(monkeypatch, root, gh)
    assert result.exit_code == 0 and f"Refs {OWN}#12" in result.output, result.output
    assert f"Refs {OWN}#12" in result.output.splitlines()[-1].strip()
    assert not closing_refs(result.output, as_github=True)
    assert gh.attempted_mutations == 0


def _off_default(tmp_path: Path, how: str) -> Path:
    if how == "feature-branch":
        return _repo(tmp_path, branch="feat/x")
    root = _repo(tmp_path)
    if how == "detached":
        _git(root, "checkout", "-q", "--detach")
    elif how == "no-default-ref":
        _git(root, "update-ref", "-d", "refs/remotes/origin/main")
    return root


@pytest.mark.parametrize("how", ["feature-branch", "detached", "no-default-ref"])
def test_off_the_default_branch_resolve_closes_nothing_and_prints_the_closes_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    root = _off_default(tmp_path, how)
    owed = _owed()
    path = _journal(root, [owed, _filed(owed, f"{OWN}#12")])
    gh = _leaf()
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert gh.attempted_mutations == 0 and [op for op, _ in gh.calls] == ["list_sub_issues"]
    assert open_owed_ids(parse_journal(path.read_text())) == [], "the discharge is recorded"
    assert "closes when this branch merges" in res.output
    assert f"Closes {OWN}#12" in res.output


def test_off_the_default_branch_a_short_ref_prints_the_full_closes_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path, branch="feat/x")
    owed = _owed()
    _journal(root, [owed, _filed(owed, "#12")])
    res = _resolve(monkeypatch, root, _leaf())
    assert res.exit_code == 0, res.output
    assert f"Closes {OWN}#12" in res.output


@pytest.mark.parametrize("ref", ["#0", f"{OWN}#0", f"https://github.com/{OWN}/issues/0"])
def test_invalid_filing_never_becomes_a_close_instruction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ref: str
) -> None:
    from fr.record.pr_body import discharged_owed

    root = _repo(tmp_path, branch="feat/x")
    owed = _owed()
    path = _journal(root, [owed, _filed(owed, ref)])
    gh = FakeGhClient()
    result = _resolve(monkeypatch, root, gh)
    assert result.exit_code == 0 and "not closing" in result.output, result.output
    assert not gh.calls and "Closes " not in result.output
    assert not open_owed_ids(parse_journal(path.read_text()))
    _git(root, "add", str(path))
    _git(root, "commit", "--allow-empty", "-qm", "record discharge")
    assert discharged_owed(root) == []


def test_off_the_default_branch_a_foreign_ref_gets_no_closes_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path, branch="feat/x")
    owed = _owed()
    _journal(root, [owed, _filed(owed, "mallory/elsewhere#12")])
    gh = _leaf()
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert gh.calls == [] and gh.attempted_mutations == 0
    assert "Closes" not in res.output
    assert "not closing" in res.output and "not this repo" in res.output


# --- R15: under quiet the discharge never travels with a PR, so it closes at once -----


@pytest.fixture
def quiet_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A product clone under `placement: quiet` (origin's `fr` branch), on a feature
    branch, its origin configured as github.com/acme/widgets and served from the local
    bare repo through `insteadOf` (owed identity reads the configured url)."""
    from fr.placement import stealth

    from tests.unit.settings_repo import git, make_repo
    from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    stealth.reset_caches()
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET.replace("  labels: off\n", "  labels: on\n"))
    bare = tmp_path / "origin.git"
    url = f"https://github.com/{OWN}.git"
    git(root, "config", "remote.origin.url", url)
    git(root, "config", f"url.{bare}.insteadOf", url)
    git(root, "fetch", "-q", "origin")
    git(root, "checkout", "-q", "-b", "feat/x")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    return root


def test_under_quiet_resolve_off_the_default_branch_closes_the_issue_at_once(
    quiet_branch: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.paths import artifact_root
    from fr.owed_refs import discharge_travels

    root = quiet_branch
    assert space_for(root).placement == "quiet"
    assert not discharge_travels(root)
    owed = _owed()
    path = _journal(root, [owed, _filed(owed, f"{OWN}#12")])
    assert path.is_relative_to(artifact_root(root)), "the journal lives in the fr worktree"
    gh = OwnedGh()
    _owned_issue(gh)
    res = _resolve(monkeypatch, root, gh)
    assert res.exit_code == 0, res.output
    assert open_owed_ids(parse_journal(path.read_text())) == []
    (close,) = _calls(gh, "edit_issue_state")
    assert close["number"] == 12 and close["state"] == "CLOSED"
    (comment,) = _calls(gh, "comment_issue")
    assert comment["body"].startswith("Discharged: ")
    assert "closes when this branch merges" not in res.output
    assert "Closes" not in res.output


def test_under_quiet_the_pr_body_section_does_not_apply_and_deliver_asks_nothing(
    quiet_branch: Path,
) -> None:
    from fr.record import pr_body
    from fr.run.deliver import refuse_unclosed_owed
    from fr.run.model import RunState

    state = RunState(
        run="run-1",
        workflow="fr-goal@1",
        branch="feat/x",
        started="2026-11-15T00:00:00+00:00",
        cursor="deliver",
        steps={},
    )
    section = pr_body._owed_discharged(quiet_branch, state)
    assert section == pr_body.OWED_NOT_APPLICABLE and section != "None."
    assert pr_body.discharged_owed(quiet_branch) == []
    refuse_unclosed_owed(quiet_branch, state, "a body that closes nothing", "1", "body.md")


def test_quiet_discharge_describes_the_journal_without_claiming_issue_closure(
    quiet_branch: Path,
) -> None:
    """A fixed entry alone cannot establish whether the parent was safe to close."""
    from fr.record import pr_body
    from fr.run.model import RunState

    owed = _owed()
    filed = _filed(owed, f"{OWN}#12")
    fixed = resolution_entry(
        target=owed,
        scope=owed.scope,
        taken={owed.id, filed.id},
        created="2026-10-11T12:00:00+00:00",
        state="fixed",
        body="done",
    )
    _journal(quiet_branch, [owed, filed, fixed])
    state = RunState(
        run="run-1",
        workflow="fr-goal@1",
        branch="feat/x",
        started="2026-11-15T00:00:00+00:00",
        cursor="deliver",
        steps={},
    )
    section = pr_body._owed_discharged(quiet_branch, state)
    assert f"Refs {OWN}#12" in section and owed.id in section and "resolved" in section
    assert "settled" not in section.lower() and "closed" not in section.lower()
    from fr.record.pr_body import closing_refs

    assert closing_refs(section, as_github=True) == []  # a line that is no closing ref
    assert "Closes" not in section
    assert pr_body.discharged_owed(quiet_branch) == []


@pytest.fixture
def stealth_branch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A real stealth workspace (a tracking clone beside it, its marker recording
    stealth) on `feat/x`, the target's origin configured as github.com/acme/widgets."""
    from fr.isolation.hostworktree import HostWorktreeTarget
    from fr.placement import stealth

    from tests.unit.settings_repo import git, make_repo
    from tests.unit.stealth_repo import make_tracking

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    # The visibility port, which tests replace: every repo here is private, so no forge
    # is asked whether a github.com target may sit in a local tracking repo (R24 privacy).
    monkeypatch.setattr(stealth, "visibility", lambda repo, checkout=None: "private")
    stealth.reset_caches()
    target = make_repo(tmp_path)
    track = make_tracking(tmp_path)
    state = HostWorktreeTarget(target).up(
        profile=None, branch="feat/x", stealth=stealth.parse_ref(f"{track}@main")
    )
    # Owed identity reads the configured url.
    url = f"https://github.com/{OWN}.git"
    git(target, "config", f"url.{tmp_path / 'origin.git'}.insteadOf", url)
    git(target, "config", "remote.origin.url", url)
    monkeypatch.setenv("FR_REPO_ROOT", str(state.worktree))
    yield state.worktree
    stealth.reset_caches()


def test_under_stealth_resolve_never_prints_unchecked_commands(
    stealth_branch: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R15 under stealth: the discharge never travels with the PR, so resolve takes the
    close-at-once path, as on the default branch, and prints no closing line. Stealth sets
    `forge.issues: off` itself (`fr.settings.load._stealth`, R5/R24 of
    2026-11-04-repo-feature-settings), so no command can be authorized."""
    from fr.artifacts.paths import artifact_root
    from fr.owed_refs import discharge_travels
    from fr.placement.forge_guard import guard

    root = stealth_branch
    assert space_for(root).placement == "stealth"
    assert not discharge_travels(root)
    owed = _owed()
    path = _journal(root, [owed, _filed(owed, f"{OWN}#12")])
    assert path.is_relative_to(artifact_root(root)), "the journal lives in the tracking clone"
    fake = OwnedGh()
    _owned_issue(fake)
    res = _resolve(monkeypatch, root, guard(fake, root))  # guarded, as `client_for` does
    assert res.exit_code == 0, res.output
    assert open_owed_ids(parse_journal(path.read_text())) == []
    assert "forge.issues: off" in res.output
    assert "issue close" not in res.output
    assert [n for n, _ in fake.calls] == []  # nothing read, nothing written
    assert "closes when this branch merges" not in res.output
    assert "Closes" not in res.output


def test_under_stealth_the_pr_body_section_does_not_apply_and_deliver_asks_nothing(
    stealth_branch: Path,
) -> None:
    from fr.record import pr_body
    from fr.run.deliver import refuse_unclosed_owed
    from fr.run.model import RunState

    state = RunState(
        run="run-1",
        workflow="fr-goal@1",
        branch="feat/x",
        started="2026-11-15T00:00:00+00:00",
        cursor="deliver",
        steps={},
    )
    section = pr_body._owed_discharged(stealth_branch, state)
    assert section == pr_body.OWED_NOT_APPLICABLE and section != "None."
    assert pr_body.discharged_owed(stealth_branch) == []
    refuse_unclosed_owed(stealth_branch, state, "a body that closes nothing", "1", "body.md")


def test_under_quiet_an_unreadable_journal_or_identity_is_unknown_not_inapplicable(
    quiet_branch: Path,
) -> None:
    """l-errors-r5: an unreadable journal, or an owed identity a settled entry needs, read as
    "not applicable"."""
    import subprocess

    from fr.record import pr_body
    from fr.run.model import RunState

    state = RunState(run="run-1", workflow="fr-goal@1", branch="feat/x",
                     started="2026-11-15T00:00:00+00:00", cursor="deliver", steps={})  # fmt: skip
    owed = _owed()
    filed = _filed(owed, f"{OWN}#12")
    fixed = resolution_entry(target=owed, scope=owed.scope, taken={owed.id, filed.id},
                             created="2026-10-11T12:00:00+00:00", state="fixed",
                             body="done")  # fmt: skip
    path = _journal(quiet_branch, [owed, filed, fixed])
    subprocess.run(["git", "-C", str(quiet_branch), "config", "--unset", "remote.origin.url"],
                   check=True)  # fmt: skip
    section = pr_body._owed_discharged(quiet_branch, state)
    assert section.startswith("Unknown:") and section != pr_body.OWED_NOT_APPLICABLE, section
    path.write_bytes(b"\xff\xfe not utf-8")
    section = pr_body._owed_discharged(quiet_branch, state)
    assert section.startswith("Unknown:") and "could not be read" in section, section


# --- security review: nothing secret or local reaches the public PR body -----------------

TOKEN = "ghp_SEKRETtoken0123456789"


def _settled(root: Path) -> Path:
    owed = _owed()
    filed = _filed(owed, f"{OWN}#12")
    fixed = resolution_entry(target=owed, scope=owed.scope, taken={owed.id, filed.id},
                             created="2026-10-11T12:00:00+00:00", state="fixed",
                             body="done")  # fmt: skip
    return _journal(root, [owed, filed, fixed])


def _deliver_state():  # type: ignore[no-untyped-def]
    from fr.run.model import RunState

    return RunState(run="run-1", workflow="fr-goal@1", branch="feat/x",
                    started="2026-11-15T00:00:00+00:00", cursor="deliver", steps={})  # fmt: skip


def test_a_token_in_the_origin_url_reaches_neither_the_reason_nor_the_pr_body(
    quiet_branch: Path,
) -> None:
    """sec-redact-remote-url: `owed_identity` formatted the raw origin URL into its reason,
    and l-errors-r5 renders that reason into the public PR body."""
    import subprocess

    from fr.archive_followups import owed_identity
    from fr.record import pr_body

    _settled(quiet_branch)
    url = f"https://x-access-token:{TOKEN}@forge.example"  # names no owner/repo
    subprocess.run(["git", "-C", str(quiet_branch), "config", "remote.origin.url", url],
                   check=True)  # fmt: skip
    own, why = owed_identity(quiet_branch)
    assert own is None and TOKEN not in why and "forge.example" in why, why
    section = pr_body._owed_discharged(quiet_branch, _deliver_state())
    assert section.startswith("Unknown:") and TOKEN not in section, section


def test_an_unreadable_journal_puts_no_local_path_in_the_body_and_the_detail_on_stderr(
    quiet_branch: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """sec-sanitise-pr-body-errors: the raw OSError text (`[Errno 21] ...: '/abs/path'`)
    reached the public body. Only a sanitised reason does; the detail goes to stderr."""
    from fr.record import pr_body

    path = _settled(quiet_branch)
    path.unlink()
    path.mkdir()  # a journal fr cannot read
    section = pr_body._owed_discharged(quiet_branch, _deliver_state())
    assert section.startswith("Unknown:"), section
    assert str(path.parent) not in section and "[Errno" not in section, section
    assert str(path) in capsys.readouterr().err  # the operator still gets the detail


def test_under_stealth_an_unreadable_journal_names_no_fr_file(
    stealth_branch: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.record import pr_body

    path = _settled(stealth_branch)
    path.unlink()
    path.mkdir()
    section = pr_body._owed_discharged(stealth_branch, _deliver_state())
    assert section == "Unknown: a recorded input could not be read.", section
    assert path.name in capsys.readouterr().err


def test_a_step_owed_three_times_is_one_debt_carrying_the_first_entrys_issue(
    git_repo: Path,
) -> None:
    """#1819: only the latest owed entry of a step is debt, and it names the issue filed for
    the first; once it is discharged no debt is left."""
    first, second, third = _owed(), _owed("test-plan-step-4-2"), _owed("test-plan-step-4-3")
    entries = [first, _filed(first, f"{OWN}#12"), second, third]
    _journal(git_repo, entries)
    issues = [{"ref": f"{OWN}#12", "title": "Owed: x", "body": f"x\n<!-- fr-owed:{KEY} -->"}]
    report = compute(git_repo, forge=FakeForge(issues=issues), now=NOW, stale_days=14)
    (owed,) = report.owed
    assert owed.key == KEY and owed.ref == f"{OWN}#12"
    fixed = resolution_entry(
        target=third,
        scope="spec",
        taken={e.id for e in entries},
        created="2026-10-11T12:00:00+00:00",
        state="fixed",
        body="walked",
    )
    _journal(git_repo, [fixed])  # appended to the same journal
    report = compute(git_repo, forge=FakeForge(issues=issues), now=NOW, stale_days=14)
    assert list(report.owed) == []
