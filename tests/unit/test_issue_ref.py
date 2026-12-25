"""One parser for an issue reference (super-fr#1854, spec 2026-12-batch-triage-board-fixes R6)."""

from __future__ import annotations

import pytest
from fr.triage.issue_ref import IssueRef, IssueRefError, check_host, parse_issue_ref


@pytest.mark.parametrize(
    ("text", "kwargs", "expected"),
    [
        ("owner/repo#5", {}, IssueRef("github.com", "owner/repo", 5, gitlab=False)),
        (
            "https://github.com/o/r/issues/5",
            {},
            IssueRef("github.com", "o/r", 5, gitlab=False),
        ),
        (
            "https://github.com/o/r/issues/5/",
            {},
            IssueRef("github.com", "o/r", 5, gitlab=False),
        ),
        (
            "https://ghe.example.com:8443/o/r/issues/12",
            {},
            IssueRef("ghe.example.com:8443", "o/r", 12, gitlab=False),
        ),
        (
            "https://gitlab.example.com/g/p/-/issues/7",
            {},
            IssueRef("gitlab.example.com", "g/p", 7, gitlab=True),
        ),
        ("5", {"repo": "derio-net/x"}, IssueRef("github.com", "derio-net/x", 5, gitlab=False)),
        ("5", {"repo": "group/sub/p"}, IssueRef("github.com", "group/sub/p", 5, gitlab=False)),
        (
            "owner/my.repo_2-b#5",
            {"host": "GHE.example.com:8443"},
            IssueRef("ghe.example.com:8443", "owner/my.repo_2-b", 5, gitlab=False),
        ),
        ("  owner/repo#5  ", {}, IssueRef("github.com", "owner/repo", 5, gitlab=False)),
    ],
)
def test_an_accepted_reference(text: str, kwargs: dict[str, str], expected: IssueRef) -> None:
    assert parse_issue_ref(text, **kwargs) == expected


@pytest.mark.parametrize(
    ("text", "kwargs"),
    [
        ("../..#5", {}),
        ("./x#5", {}),
        ("o/..#5", {}),
        ("../x#5", {}),
        ("https://h/../../issues/5", {}),
        ("https://github.com/o/../issues/5", {}),
        ("ownér/repo#5", {}),
        ("owner/repö#5", {}),
        ("https://github.com/ownér/r/issues/5", {}),
        ("owner/repo#0", {}),
        ("owner/repo#05", {}),
        ("owner/repo#" + "9" * 5000, {}),
        ("https://github.com/o/r/issues/" + "9" * 5000, {}),
        ("9" * 5000, {"repo": "o/r"}),
        ("owner/repo", {}),
        ("5", {}),
        ("5", {"repo": "../.."}),
        ("5", {"repo": "solo"}),
        ("https://-bad.com/o/r/issues/5", {}),
        ("https://bad-.com/o/r/issues/5", {}),
        ("https://.bad.com/o/r/issues/5", {}),
        ("https://bad.com./o/r/issues/5", {}),
        ("https://a..b/o/r/issues/5", {}),
        ("https://h:port/o/r/issues/5", {}),
        ("https://h:/o/r/issues/5", {}),
        ("http://github.com/o/r/issues/5", {}),
        ("owner/repo#5", {"host": "h/x"}),
        ("owner/repo#5", {"host": "h x"}),
        ("owner/repo#5", {"host": ".."}),
        ("owner/repo#5", {"host": ""}),
        ("owner/repo#5", {"host": "h:99x"}),
        ("owner/repo#5", {"repo": "acme/other"}),
        ("https://github.com/o/r/issues/5", {"repo": "acme/other"}),
        ("https://ghe.example.com/o/r/issues/5", {"host": "github.com"}),
    ],
)
def test_a_refused_reference(text: str, kwargs: dict[str, str]) -> None:
    with pytest.raises(IssueRefError):
        parse_issue_ref(text, **kwargs)


def test_a_url_and_an_agreeing_host_or_repo_are_one_reference() -> None:
    ref = parse_issue_ref(
        "https://GHE.example.com/O/R/issues/5", host="ghe.example.com", repo="o/r"
    )
    assert ref == IssueRef("GHE.example.com", "O/R", 5, gitlab=False)


@pytest.mark.parametrize(
    "host", ["github.com", "ghe.example.com:8443", "localhost", "a-b.c", "x1.example.io:1"]
)
def test_a_well_formed_host_is_accepted(host: str) -> None:
    assert check_host(host) == host


@pytest.mark.parametrize(
    "host",
    ["", "-a.com", "a-.com", ".a.com", "a.com.", "a..b", "..", "a/b", "a b", "a:", "a:x", "a:1:2",
     "hé.com", "a@b"],
)  # fmt: skip
def test_a_malformed_host_is_refused(host: str) -> None:
    with pytest.raises(IssueRefError):
        check_host(host)


@pytest.mark.parametrize(
    ("text", "kwargs"),
    [
        ("https://me:opaque-secret@github.com/o/r/issues/1", {}),
        ("http://me:opaque-secret@github.com/o/r", {}),
        ("https://github.com/o/r/issues/1?access_token=opaque-secret", {}),
        ("https://github.com/o/r/issues/1#access_token=opaque-secret", {}),
        ("https://github.com/o/r/issues/1#key=opaque-secret", {}),
        ("https://github.com/o/r/issues/1?opaque-secret", {}),
        ("me:opaque-secret@github.com/o/r/issues/1", {}),
        ("ghp_opaque" + "d" * 36, {}),
        ("o/r#1", {"host": "me:opaque-secret@github.com"}),
        ("o/r#1", {"host": "https://github.com/?token=opaque-secret"}),
        ("5", {"repo": "https://me:opaque-secret@github.com/o/r"}),
        ("o/r#5", {"repo": "https://me:opaque-secret@github.com/o/r"}),
    ],
)
def test_a_refusal_never_repeats_a_credential(text: str, kwargs: dict[str, str]) -> None:
    """l-security-r9, r10."""
    with pytest.raises(IssueRefError) as refused:
        parse_issue_ref(text, **kwargs)
    assert "opaque" not in str(refused.value)


def test_a_refusal_quotes_a_plain_reference() -> None:
    with pytest.raises(IssueRefError, match=r"'\.\./x#5' is not an issue"):
        parse_issue_ref("../x#5")
