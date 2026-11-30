"""`fr triage issue show` (forge-text-redaction R8): resolve a ref, read, print."""

from __future__ import annotations

from typing import Any

import pytest
from fr.cli import app
from fr.commands import triage_issue_cmd
from fr.gh import GhError
from fr.ghclient import UnsupportedBatchOps
from fr.triage.issue_show import render_issue
from fr.triage.model import TriageConfig
from typer.testing import CliRunner

ISSUE = {
    "number": 5,
    "title": "the title",
    "body": "the body",
    "url": "https://github.com/derio-net/x/issues/5",
    "state": "OPEN",
    "labels": [],
    "author": {"login": "owen"},
    "authorAssociation": "OWNER",
}
COMMENTS = [
    {
        "id": 1,
        "author": "carl",
        "is_bot": False,
        "association": "CONTRIBUTOR",
        "body": "outside words",
        "created_at": "2026-11-30T10:00:00Z",
    }
]


class FakeClient:
    def __init__(self, *, view_error: Exception | None = None) -> None:
        self.view_error = view_error
        self.reads: list[str] = []

    def view_issue_record(self, repo: str, number: int) -> dict[str, Any]:
        self.reads.append(f"view {repo}#{number}")
        if self.view_error is not None:
            raise self.view_error
        return dict(ISSUE)

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        return [dict(c) for c in COMMENTS]

    def read_file_at_ref(self, repo: str, path: str, ref: str) -> str:
        return "pr_authors: [helper]\n"

    def viewer_login(self) -> str:
        return "operator"

    def read_file(self, repo: str, path: str) -> str:
        raise RuntimeError("Not Found (HTTP 404)")


def _show(monkeypatch: pytest.MonkeyPatch, client: Any, *args: str) -> Any:
    urls: list[str] = []

    def make(url: str) -> Any:
        urls.append(url)
        return client

    monkeypatch.setattr(triage_issue_cmd, "make_client", make)
    result = CliRunner().invoke(app, ["triage", "issue", "show", *args])
    result.urls = urls  # type: ignore[attr-defined]
    return result


def _expected() -> str:
    lines = render_issue(
        ISSUE, COMMENTS, TriageConfig(pr_authors=["helper"]), "operator", key="derio-net/x#5"
    )
    return "\n".join(lines)


@pytest.mark.parametrize(
    "args",
    [
        ("derio-net/x#5",),
        ("https://github.com/derio-net/x/issues/5",),
        ("5", "--repo", "derio-net/x"),
    ],
    ids=["key", "url", "number"],
)
def test_every_ref_spelling_prints_the_rendering(
    monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...]
) -> None:
    client = FakeClient()
    out = _show(monkeypatch, client, *args)
    assert out.exit_code == 0, out.output
    assert client.reads == ["view derio-net/x#5"]
    flat = " ".join(out.output.split())
    for line in _expected().splitlines():
        assert " ".join(line.split()) in flat
    assert "outside words" not in out.output and "withheld: outside author" in out.output


def test_a_bare_number_needs_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    out = _show(monkeypatch, FakeClient(), "5")
    assert out.exit_code == 2


def test_a_forge_error_exits_two_with_the_reason_redacted(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "ghp_" + "a" * 36
    out = _show(
        monkeypatch, FakeClient(view_error=GhError(f"HTTP 502 token {secret}")), "derio-net/x#5"
    )
    assert out.exit_code == 2
    assert secret not in out.output and "HTTP 502" in out.output


def test_a_forge_that_cannot_list_comments_exits_two_naming_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Glab(UnsupportedBatchOps, FakeClient):
        pass

    out = _show(monkeypatch, Glab(), "https://gitlab.example.com/g/p/-/issues/5")
    assert out.exit_code == 2
    assert "gitlab.example.com" in out.output


def test_a_pull_request_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    class Pr(FakeClient):
        def view_issue_record(self, repo: str, number: int) -> dict[str, Any]:
            return {**ISSUE, "url": "https://github.com/derio-net/x/pull/5"}

    assert _show(monkeypatch, Pr(), "derio-net/x#5").exit_code == 2


def test_help_works() -> None:
    result = CliRunner().invoke(app, ["triage", "issue", "show", "--help"])
    assert result.exit_code == 0 and "--repo" in result.output
