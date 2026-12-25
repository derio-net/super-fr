"""`fr debt issue` (spec 2026-10-11-debt-engine R9-R11) against a recording forge double."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import debt_cmd
from fr.debt import render
from fr.debt.model import AcceptanceDebt, DebtReport, DebtRow, SourceStatus
from fr.ghclient import ListingCapped
from fr.triage.config_trust import reviewed_config
from fr.triage.errors import ConfigError
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient, FakeGhError

runner = CliRunner()
SLUG = "derio-net/widgets"
LEGACY = "Counts: skipped 1.\n\n<!-- fr-acceptance-digest -->\n\n_generated_"


def _report(debt: bool, *, unavailable: bool = False) -> DebtReport:
    rows = (DebtRow(id="a", status="unwired", acceptance="does a"),) if debt else ()
    acc = AcceptanceDebt(by_status={"unwired": 1} if debt else {"ci": 1}, rows=rows)
    sources = {"forge": SourceStatus(state="unavailable", why="down")} if unavailable else {}
    return DebtReport(acceptance=acc, sources=sources, generated_at="2026-10-11T00:00:00+00:00")


class Gh(FakeGhClient):
    capped = False
    author_is_bot: bool | None = None  # the `is_bot` every listed author record carries

    def list_open_issues_with_body(self, repo, *, search, limit):  # noqa: ANN001, ANN201
        got = super().list_open_issues_with_body(repo, search=search, limit=limit)
        if self.author_is_bot is not None:
            for issue in got:
                issue["author"]["is_bot"] = self.author_is_bot
        if self.capped:
            raise ListingCapped(got, limit)
        return got


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Gh, dict[str, DebtReport]]:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "remote", "add", "origin", f"https://github.com/{SLUG}.git"],
        check=True,
    )
    monkeypatch.setenv("FR_REPO_ROOT", str(tmp_path))
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    gh = Gh()
    box = {"report": _report(True)}
    monkeypatch.setattr(debt_cmd, "_client", lambda root: gh)
    monkeypatch.setattr(debt_cmd, "_compute", lambda root, c, slug, days, **kw: box["report"])
    from fr.triage import config_trust

    # no triage configuration unless a test names one (2026-12-batch-forge-writes R8)
    monkeypatch.setattr(config_trust, "reviewed_config", lambda *a, **k: None)
    return gh, box


def _mutations(gh: Gh) -> list[str]:
    return [n for n, _ in gh.calls if n in {"create_issue", "edit_issue", "close_issue"}]


def test_without_yes_it_previews_and_writes_nothing(env: tuple[Gh, dict]) -> None:
    gh, _ = env
    r = runner.invoke(app, ["debt", "issue"])
    assert r.exit_code == 0, r.output
    assert "create: widgets: Technical debt" in r.output and "preview" in r.output
    assert _mutations(gh) == []


def test_creates_the_titled_issue(env: tuple[Gh, dict]) -> None:
    gh, _ = env
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    made = gh.issues[(SLUG, 1)] if (SLUG, 1) in gh.issues else next(iter(gh.issues.values()))
    create = next(c for n, c in gh.calls if n == "create_issue")
    assert create["title"] == "widgets: Technical debt" and render.MARKER in create["body"]
    assert made.body == create["body"]


def test_renames_a_legacy_digest_issue_in_place_with_both_markers(env: tuple[Gh, dict]) -> None:
    gh, _ = env
    gh.add_issue(SLUG, 7, body=LEGACY)
    gh.issue_titles[(SLUG, 7)] = "Acceptance debt"
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    assert _mutations(gh) == ["edit_issue"]
    body = gh.issues[(SLUG, 7)].body
    assert gh.issue_titles[(SLUG, 7)] == "widgets: Technical debt"
    assert render.MARKER in body and "fr-debt-figures:" in body
    assert render.parse_figures(body) is not None


def test_refreshes_an_issue_that_already_carries_the_new_marker(env: tuple[Gh, dict]) -> None:
    gh, _ = env
    gh.add_issue(SLUG, 4, body=f"old\n\n{render.MARKER}\n")
    assert runner.invoke(app, ["debt", "issue", "--yes"]).exit_code == 0
    assert _mutations(gh) == ["edit_issue"] and gh.calls[-1][1]["number"] == 4


def test_several_issues_use_the_oldest_and_warn(env: tuple[Gh, dict]) -> None:
    gh, _ = env
    gh.add_issue(SLUG, 9, body=f"{render.MARKER}\n")
    gh.add_issue(SLUG, 3, body=LEGACY)
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    assert "::warning::" in r.output and "#3" in r.output and "#9" in r.output
    assert [c["number"] for n, c in gh.calls if n == "edit_issue"] == [3]


def test_an_issue_merely_quoting_the_marker_is_not_the_debt_issue(env: tuple[Gh, dict]) -> None:
    gh, _ = env
    gh.add_issue(SLUG, 2, body=f"the digest writes `{render.MARKER}` somewhere")
    assert runner.invoke(app, ["debt", "issue", "--yes"]).exit_code == 0
    assert _mutations(gh) == ["create_issue"]


def test_zero_debt_cannot_close_a_parent(env: tuple[Gh, dict]) -> None:
    from fr.issue_relations import QualifiedIssue

    gh, box = env
    box["report"] = _report(False)
    gh.add_issue(SLUG, 1189, body=f"{render.MARKER}\n")
    gh.add_issue(SLUG, 1191, parent=QualifiedIssue(SLUG, 1189))
    result = runner.invoke(app, ["debt", "issue", "--yes"])
    assert result.exit_code == 1 and "#1191" in result.output
    assert gh.attempted_mutations == 0


def test_zero_debt_closes_the_issue_with_a_comment(env: tuple[Gh, dict]) -> None:
    gh, box = env
    box["report"] = _report(False)
    gh.add_issue(SLUG, 5, body=f"{render.MARKER}\n")
    assert runner.invoke(app, ["debt", "issue", "--yes"]).exit_code == 0
    closed = next(c for n, c in gh.calls if n == "close_issue")
    assert closed["number"] == 5 and closed["comment"]
    assert gh.issues[(SLUG, 5)].state == "CLOSED"


def test_p3_r6_zero_debt_under_comments_off_closes_the_issue_with_no_comment(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R9: `forge.comments: off` writes no comment, so the zero-debt close is a bare state
    change (the issue is still closed: closing is an `issues` write)."""
    import types

    from fr.settings.model import parse_settings

    quiet = parse_settings({"forge": {"comments": "off"}}, source="test")
    monkeypatch.setattr(
        "fr.settings.load_settings", lambda _root: types.SimpleNamespace(settings=quiet)
    )
    gh, box = env
    box["report"] = _report(False)
    gh.add_issue(SLUG, 5, body=f"{render.MARKER}\n")
    result = runner.invoke(app, ["debt", "issue", "--yes"])
    assert result.exit_code == 0, result.output
    assert not [n for n, _ in gh.calls if n in ("close_issue", "comment_issue")]
    (state,) = [c for n, c in gh.calls if n == "edit_issue_state"]
    assert state["number"] == 5 and state["state"] == "CLOSED"
    assert gh.issues[(SLUG, 5)].state == "CLOSED"


def test_zero_debt_with_no_issue_files_nothing(env: tuple[Gh, dict]) -> None:
    gh, box = env
    box["report"] = _report(False)
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0 and _mutations(gh) == []


def test_an_unreadable_source_is_never_read_as_zero_debt(env: tuple[Gh, dict]) -> None:
    gh, box = env
    box["report"] = _report(False, unavailable=True)
    gh.add_issue(SLUG, 5, body=f"{render.MARKER}\n")
    assert runner.invoke(app, ["debt", "issue", "--yes"]).exit_code == 0
    assert _mutations(gh) == ["edit_issue"]


def test_a_capped_listing_that_found_nothing_refuses_to_open_a_duplicate(
    env: tuple[Gh, dict],
) -> None:
    gh, _ = env
    gh.capped = True
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 1 and "::warning::partial" in r.output
    assert _mutations(gh) == []


def test_a_forge_refusal_is_named_and_exits_nonzero(env: tuple[Gh, dict]) -> None:
    from tests.unit.fakes import FakeGhError

    gh, _ = env
    gh.fail_on_mutation = 0
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 1 and "forge refused" in r.output
    assert isinstance(FakeGhError("x"), Exception)


def test_the_identity_is_the_origin_remote_never_the_matrix(
    env: tuple[Gh, dict], tmp_path: Path
) -> None:
    gh, _ = env
    from tests.unit.acceptance_helpers import write_fragments

    write_fragments(tmp_path, [], repo="evil/elsewhere", feature="legacy")
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 1 and "fragments name evil/elsewhere" in r.output
    assert _mutations(gh) == []


def test_an_unusable_issue_number_is_refused(env: tuple[Gh, dict]) -> None:
    gh, _ = env
    gh.add_issue(SLUG, 5, body=f"{render.MARKER}\n")
    orig: Any = gh.list_open_issues_with_body
    gh.list_open_issues_with_body = lambda *a, **k: [  # type: ignore[method-assign]
        {**i, "number": "--web"} for i in orig(*a, **k)
    ]
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 1 and "unusable issue number" in r.output


def test_a_marker_bearing_issue_by_another_author_is_ignored_not_edited(
    env: tuple[Gh, dict],
) -> None:
    gh, _ = env
    gh.add_issue(SLUG, 8, body=f"{render.MARKER}\n")
    gh.issue_authors[(SLUG, 8)] = "mallory\x1b[31m"
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    assert "ignoring issue #8 by mallory?[31m" in r.output and "\x1b" not in r.output
    assert gh.issues[(SLUG, 8)].body == f"{render.MARKER}\n"
    assert _mutations(gh) == ["create_issue"]


def test_the_bot_authored_legacy_issue_is_renamed(env: tuple[Gh, dict]) -> None:
    gh, _ = env
    gh.add_issue(SLUG, 363, body=LEGACY)
    gh.issue_titles[(SLUG, 363)] = "Acceptance debt"
    gh.issue_authors[(SLUG, 363)] = "github-actions[bot]"
    assert runner.invoke(app, ["debt", "issue", "--yes"]).exit_code == 0
    assert gh.issue_titles[(SLUG, 363)] == "widgets: Technical debt"
    assert _mutations(gh) == ["edit_issue"]


@pytest.mark.parametrize(
    ("login", "is_bot", "edited"),
    [
        ("github-actions[bot]", None, True),
        ("app/github-actions", None, True),
        ("github-actions", True, True),
        ("github-actions", False, False),  # super-fr#1853: a user by that name
        ("github-actions", None, False),  # an account not known to be the bot
    ],
)
def test_the_workflow_bot_is_known_by_its_account_type(
    env: tuple[Gh, dict], login: str, is_bot: bool | None, edited: bool
) -> None:
    gh, _ = env
    gh.add_issue(SLUG, 363, body=f"{render.MARKER}\n")
    gh.issue_authors[(SLUG, 363)] = login
    gh.author_is_bot = is_bot
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    assert _mutations(gh) == (["edit_issue"] if edited else ["create_issue"])
    assert ("ignoring issue #363" in r.output) is not edited


def _unavailable_report(**why: str) -> DebtReport:
    return DebtReport(
        acceptance=AcceptanceDebt(by_status={"unwired": 1}),
        sources={k: SourceStatus(state="unavailable", why=v) for k, v in why.items()},
        generated_at="2026-10-11T00:00:00+00:00",
    )


@pytest.mark.parametrize("flags", [[], ["--yes"]], ids=["preview", "yes"])
def test_every_unavailable_source_is_named_on_stderr_before_any_write(
    env: tuple[Gh, dict], flags: list[str]
) -> None:
    _, box = env
    token = "ghp_" + "a" * 30
    box["report"] = _unavailable_report(
        forge=f"UnsupportedForgeOperation: `list_issues` is not supported {token}\x1b[31m",
        git="GitError: fetch failed",
    )
    r = runner.invoke(app, ["debt", "issue", *flags])
    assert r.exit_code == 0, r.output
    err = [ln for ln in r.stderr.splitlines() if ln.startswith("unavailable: ")]
    assert [ln.split(":")[1].strip() for ln in err] == ["forge", "git"]
    assert "UnsupportedForgeOperation" in err[0] and "GitError: fetch failed" in err[1]
    assert token not in r.stderr and "\x1b" not in r.stderr


SECRET = "https://x-access-token:SECRET@github.com/o/r.git"


def test_an_error_source_shows_only_its_category_in_the_body() -> None:
    report = DebtReport(
        acceptance=AcceptanceDebt(by_status={"ci": 1}),
        sources={
            "forge": SourceStatus(
                state="unavailable", why=f"fatal: {SECRET} /Users/me/x ghp_" + "a" * 30
            ),
            "git": SourceStatus(state="read", why=f"local ref; fetch failed: {SECRET}"),
        },
        generated_at="2026-10-11T00:00:00+00:00",
    )
    body = render.markdown(report)
    assert "forge: forge error" in body and "git: fetch failed" in body
    for leak in ("SECRET", "x-access-token", "/Users/me", "ghp_"):
        assert leak not in body


def test_redact_removes_credentials_tokens_and_home_paths() -> None:
    out = render.redact(
        f"{SECRET} glpat-abcdefghij1234 github_pat_{'b' * 25} gho_{'c' * 25} /home/ann/repo"
    )
    assert "SECRET" not in out and "glpat" not in out and "github_pat" not in out
    assert "gho_" not in out and "/home/ann" not in out and "~/repo" in out
    assert "https://***@github.com" in out


def test_a_forge_error_carrying_a_credential_url_is_redacted_on_the_terminal(
    env: tuple[Gh, dict],
) -> None:
    from tests.unit.fakes import FakeGhError

    gh, _ = env

    def boom(*a: object, **k: object) -> None:
        raise FakeGhError(f"cannot reach {SECRET}")

    gh.create_issue = boom  # type: ignore[method-assign]
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 1 and "SECRET" not in r.output and "***@" in r.output


def test_a_403_on_the_viewer_lookup_in_actions_means_the_workflow_bot(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    gh, _ = env
    gh.add_issue(SLUG, 363, body=LEGACY)
    gh.issue_authors[(SLUG, 363)] = "github-actions[bot]"

    def forbidden() -> str:
        raise RuntimeError("HTTP 403: Resource not accessible by integration (user)")

    gh.authenticated_login = forbidden  # type: ignore[method-assign]
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0 and "cannot tell who the viewer is" not in r.output
    assert _mutations(gh) == ["edit_issue"]
    monkeypatch.delenv("GITHUB_ACTIONS")
    assert "cannot tell who the viewer is" in runner.invoke(app, ["debt", "issue"]).output


# ---- 2026-12-batch-forge-writes R6, R8: the repo's pr_authors count ----


def _authors(monkeypatch: pytest.MonkeyPatch, *logins: str, error: Exception | None = None) -> None:
    """The repo's reviewed triage configuration lists *logins* as `pr_authors` (or its read
    raises *error*)."""
    from fr.triage import config_trust
    from fr.triage.model import TriageConfig

    def read(client: object, repo: str, root: Path | None, **_: object) -> TriageConfig:
        import os

        assert repo == SLUG and root is not None and root.samefile(os.environ["FR_REPO_ROOT"])
        if error is not None:
            raise error
        return TriageConfig(pr_authors=list(logins))

    monkeypatch.setattr(config_trust, "reviewed_config", read)


def test_the_pr_authors_are_those_of_the_repo_s_own_reviewed_configuration(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r4 (R6, R8): the real read, over the default branch of this repo."""
    from fr.triage import config_trust

    gh, _ = env
    monkeypatch.setattr(config_trust, "reviewed_config", reviewed_config)
    gh.remote_tree[(SLUG, ".fr/triage.yaml")] = "pr_authors: [fr-two]\n"
    gh.add_issue(SLUG, 4, body=f"old\n\n{render.MARKER}\n")
    gh.issue_authors[(SLUG, 4)] = "fr-two"
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    assert _mutations(gh) == ["edit_issue"] and gh.calls[-1][1]["number"] == 4


@pytest.mark.parametrize("author", ["fr-two", "FR-Two"])
def test_a_debt_issue_by_a_pr_authors_login_is_refreshed(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch, author: str
) -> None:
    gh, _ = env
    _authors(monkeypatch, "fr-two")
    gh.add_issue(SLUG, 4, body=f"old\n\n{render.MARKER}\n")
    gh.issue_authors[(SLUG, 4)] = author
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    assert _mutations(gh) == ["edit_issue"] and gh.calls[-1][1]["number"] == 4


def test_a_pr_authors_login_counts_where_the_viewer_cannot_be_read(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r4: the token of a workflow may not read `/user`; no duplicate is opened."""
    gh, _ = env
    _authors(monkeypatch, "fr-two")
    gh.add_issue(SLUG, 4, body=f"old\n\n{render.MARKER}\n")
    gh.issue_authors[(SLUG, 4)] = "fr-two"

    def forbidden() -> str:
        raise RuntimeError("HTTP 403: Resource not accessible by integration (user)")

    gh.authenticated_login = forbidden  # type: ignore[method-assign]
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    assert _mutations(gh) == ["edit_issue"] and gh.calls[-1][1]["number"] == 4


def test_a_debt_issue_by_a_pr_authors_login_is_closed_at_zero_debt(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    gh, box = env
    box["report"] = _report(False)
    _authors(monkeypatch, "fr-two")
    gh.add_issue(SLUG, 5, body=f"{render.MARKER}\n")
    gh.issue_authors[(SLUG, 5)] = "fr-two"
    assert runner.invoke(app, ["debt", "issue", "--yes"]).exit_code == 0
    assert gh.issues[(SLUG, 5)].state == "CLOSED"


def test_a_debt_issue_by_a_stranger_is_left_and_named(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    gh, _ = env
    _authors(monkeypatch, "fr-two")
    gh.add_issue(SLUG, 8, body=f"{render.MARKER}\n")
    gh.issue_authors[(SLUG, 8)] = "mallory"
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    assert "ignoring issue #8 by mallory" in r.output
    assert _mutations(gh) == ["create_issue"]


@pytest.mark.parametrize(("is_bot", "edited"), [(True, True), (False, False), (None, False)])
def test_a_listed_bot_never_matches_a_user_of_its_name(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch, is_bot: bool | None, edited: bool
) -> None:
    gh, _ = env
    _authors(monkeypatch, "x[bot]")
    gh.add_issue(SLUG, 4, body=f"{render.MARKER}\n")
    gh.issue_authors[(SLUG, 4)] = "x"
    gh.author_is_bot = is_bot
    assert runner.invoke(app, ["debt", "issue", "--yes"]).exit_code == 0
    assert _mutations(gh) == (["edit_issue"] if edited else ["create_issue"])


@pytest.mark.parametrize(
    "error",
    [ConfigError("cannot read or validate .fr/triage.yaml"), FakeGhError("HTTP 502: bad gateway")],
    ids=["invalid configuration", "forge error"],
)
def test_unreadable_pr_authors_say_so_once_and_trust_only_the_viewer_and_the_bot(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    gh, _ = env
    _authors(monkeypatch, error=error)
    gh.add_issue(SLUG, 4, body=f"{render.MARKER}\n")  # the viewer's
    gh.add_issue(SLUG, 6, body=f"{render.MARKER}\n")
    gh.issue_authors[(SLUG, 6)] = "fr-two"
    gh.add_issue(SLUG, 7, body=f"{render.MARKER}\n")
    gh.issue_authors[(SLUG, 7)] = "github-actions[bot]"
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    lines = [ln for ln in r.output.splitlines() if "pr_authors not read" in ln]
    assert len(lines) == 1, r.output
    assert "ignoring issue #6 by fr-two" in r.output
    assert "ignoring issue #4" not in r.output and "ignoring issue #7" not in r.output


class _Config:
    """A forge that serves files, and fails or serves *answer* for the triage configuration."""

    def __init__(self, answer: Exception | str) -> None:
        self.answer = answer

    def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        if path.endswith("triage.yaml") and "fr-config" not in ref:
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        raise FakeGhError("HTTP 404: Not Found")


@pytest.mark.parametrize(
    ("answer", "said", "not_said"),
    [
        (
            FakeGhError("HTTP 403: API rate limit exceeded, token=abc123"),
            "rate limit exceeded",
            "check the default ref",
        ),
        (
            UnicodeDecodeError("utf-8", b"\xe9", 0, 1, "invalid continuation byte"),
            "check the default ref",
            "continuation byte",
        ),
        ("pr_authors: {not: a list}\n", "check the default ref", "not: a list"),
    ],
    ids=["outage", "not utf-8", "invalid"],
)
def test_the_line_for_unread_pr_authors_names_the_cause(
    answer: Exception | str, said: str, not_said: str
) -> None:
    """p1-r4, p1-r5: an outage is told as one, never as a configuration to fix; a file that
    cannot be decoded is a line too, never a traceback; no secret and no file text is shown."""
    from fr.triage.config_trust import trusted_accounts

    accounts, line = trusted_accounts(_Config(answer), SLUG, None, "me")  # type: ignore[arg-type]
    assert accounts == {"me"}
    assert line is not None and said in line and not_said not in line
    assert "abc123" not in line and "\n" not in line


def test_an_outage_of_the_rules_of_fr_config_is_told_as_one() -> None:
    """p1-r8: under quiet, `pr_authors` counts only while `fr-config` is protected; when that
    read fails, the operator is told of the failure, not sent to check the configuration."""
    from fr.triage.config_trust import trusted_accounts

    class _Quiet:
        def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
            if ref == "fr-config":
                if path.endswith("settings.yaml"):
                    return "schema: 1\nplacement: quiet\n"
                return "pr_authors: [fr-two]\n"
            raise FakeGhError("HTTP 404: Not Found")

        def branch_rules(self, repo: str, branch: str) -> object:
            raise FakeGhError("HTTP 502: bad gateway")

    accounts, line = trusted_accounts(_Quiet(), "o/outage", None, "me")  # type: ignore[arg-type]
    assert accounts == {"me"}
    assert line is not None and "HTTP 502: bad gateway" in line
    assert "check the default ref" not in line


def test_a_failed_fetch_of_the_configuration_tip_is_told_as_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r12: a plain forge (glab, tea) reads the configuration from the checkout; when the
    tip cannot be fetched, the line names the fetch."""
    from types import SimpleNamespace

    import fr.config.protection as protection
    import fr.config.space as space_mod
    from fr.ghclient import UnsupportedBatchOps
    from fr.triage.config_trust import trusted_accounts

    def unfetched(*_: object, **__: object) -> str:
        raise protection.UncheckedTipError("cannot fetch fr-config from origin (no route to host)")

    monkeypatch.setattr(
        space_mod, "config_space", lambda root: SimpleNamespace(default_ref="origin/main")
    )
    monkeypatch.setattr(protection, "read_checked", unfetched)
    accounts, line = trusted_accounts(UnsupportedBatchOps(), SLUG, tmp_path, "me")  # type: ignore[arg-type]
    assert accounts == {"me"}
    assert line is not None and "no route to host" in line
    assert "check the default ref" not in line


def test_a_protection_refusal_of_the_configuration_names_its_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A plain forge cannot tell whether `fr-config` is protected: the line says that, and
    does not send the operator to check a default ref that is fine."""
    from types import SimpleNamespace

    import fr.config.protection as protection
    import fr.config.space as space_mod
    from fr.ghclient import UnsupportedBatchOps
    from fr.triage.config_trust import trusted_accounts

    def refused(*_: object, **__: object) -> str:
        raise protection.ProtectionError("fr-config on g/r is not protected (cannot read rules)")

    monkeypatch.setattr(
        space_mod, "config_space", lambda root: SimpleNamespace(default_ref="origin/main")
    )
    monkeypatch.setattr(protection, "read_checked", refused)
    accounts, line = trusted_accounts(UnsupportedBatchOps(), SLUG, tmp_path, "me")  # type: ignore[arg-type]
    assert accounts == {"me"}
    assert line is not None and "fr-config on g/r is not protected (cannot read rules)" in line
    assert "check the default ref" not in line


def test_the_whole_refusal_reaches_the_terminal(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The remedy and what follows from the refusal stand at the end of a long line."""
    from fr.config.protection import fix_text

    _authors(monkeypatch, error=ConfigError(f"fr-config is not protected; {fix_text('fr-config')}"))
    r = runner.invoke(app, ["debt", "issue"])
    text = " ".join(r.output.split())
    assert "scripts/setup-config-app.sh" in text
    assert "no other account's issues or comments count as fr's own" in text


@pytest.mark.parametrize(
    ("text", "said"),
    [(None, False), ("# nothing\n", False), ("pr_authors: [fr-two\n", True)],
    ids=["missing", "empty", "malformed"],
)
def test_a_plain_forge_s_configuration_file_as_it_may_stand(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str | None, said: bool
) -> None:
    """GitLab and Gitea read the file from the checkout: no file and an empty one are the
    defaults, a malformed one is a line, and none is a traceback."""
    from types import SimpleNamespace

    import fr.config.protection as protection
    import fr.config.space as space_mod
    from fr.ghclient import UnsupportedBatchOps
    from fr.triage.config_trust import trusted_accounts

    monkeypatch.setattr(
        space_mod, "config_space", lambda root: SimpleNamespace(default_ref="origin/main")
    )
    monkeypatch.setattr(protection, "read_checked", lambda *_, **__: text)
    accounts, line = trusted_accounts(UnsupportedBatchOps(), SLUG, tmp_path, "me")  # type: ignore[arg-type]
    assert accounts == {"me"} and (line is not None) is said
    assert line is None or ("check the default ref" in line and "fr-two" not in line)


def test_an_unknown_default_ref_trusts_the_viewer_alone_and_says_what_to_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    import fr.config.space as space_mod
    from fr.ghclient import UnsupportedBatchOps
    from fr.triage.config_trust import trusted_accounts

    monkeypatch.setattr(space_mod, "config_space", lambda root: SimpleNamespace(default_ref=None))
    accounts, line = trusted_accounts(UnsupportedBatchOps(), SLUG, tmp_path, "me")  # type: ignore[arg-type]
    assert accounts == {"me"} and line is not None and "check the default ref" in line


@pytest.mark.parametrize("case", ["grant", "none", "malformed"])
def test_a_refusal_of_the_quiet_switch_keeps_its_text(
    monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """Neither a bare 404 nor "check .fr/triage.yaml": the switch is what to look at."""
    from types import SimpleNamespace

    from fr.triage import config_trust

    sha = "a" * 40

    class _Quiet:
        def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
            if ref == "fr-config" and path.endswith("settings.yaml"):
                return "placement: [quiet\n" if case == "malformed" else "placement: quiet\n"
            if ref == sha and case == "none":
                return "forge: {}\n"
            raise FakeGhError("HTTP 404: Not Found")

    if case != "malformed":
        monkeypatch.setattr(config_trust, "for_read", lambda *_: SimpleNamespace(sha=sha))
    accounts, line = config_trust.trusted_accounts(_Quiet(), "o/r", None, "me")  # type: ignore[arg-type]
    assert accounts == {"me"} and line is not None
    said = {
        "grant": f"cannot verify the quiet switch at {sha}; check access and renew the grant",
        "none": f"no quiet switch at {sha}",
        "malformed": "its configuration switch cannot be read",
    }
    assert said[case] in line
    assert "check the default ref" not in line


def test_no_triage_configuration_trusts_the_viewer_and_the_bot_as_before(
    env: tuple[Gh, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import config_trust

    gh, _ = env
    monkeypatch.setattr(config_trust, "reviewed_config", lambda *a, **k: None)
    gh.add_issue(SLUG, 4, body=f"{render.MARKER}\n")
    gh.add_issue(SLUG, 6, body=f"{render.MARKER}\n")
    gh.issue_authors[(SLUG, 6)] = "fr-two"
    r = runner.invoke(app, ["debt", "issue", "--yes"])
    assert r.exit_code == 0, r.output
    assert "pr_authors not read" not in r.output and "ignoring issue #6 by fr-two" in r.output
    assert _mutations(gh) == ["edit_issue"] and gh.calls[-1][1]["number"] == 4
