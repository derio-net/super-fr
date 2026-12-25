"""Tests for the production GlabClient (`fr.real_glabclient.RealGlabClient`).

GitLab's OWN raw shapes (REST + `glab api`) — deliberately NOT reusing
GitHub's GraphQL-shaped fixtures from test_real_ghclient.py, which don't
generalize (per the design doc's research). We monkeypatch
`fr.glab._run_glab` to return canned JSON and assert the coercion logic
without spawning real subprocesses.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fr import glab as _glab
from fr.real_glabclient import RealGlabClient, _coerce_ci_state


@pytest.fixture(autouse=True)
def _glab_logged_in(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """glab logged into the fixture host `gl.corp.com`, so the host trust gate
    (`fr.glab.host_env`, gh#1014) lets this file's hosted calls through."""
    d = tmp_path / "glab-config"
    d.mkdir()
    (d / "config.yml").write_text("hosts:\n    gl.corp.com: {}\n")
    monkeypatch.setenv("GLAB_CONFIG_DIR", str(d))


def _fake_run_glab_factory(returns: dict[tuple[str, ...], str]):
    """Build a `_run_glab` stand-in that dispatches by argv prefix.

    Accepts `**kwargs` so it tolerates the keyword-only `host=` every
    `_run_glab` call carries since gh-486 (spec §4.C)."""

    def _run(args: list[str], **kwargs: object) -> str:
        for prefix, value in returns.items():
            if tuple(args[: len(prefix)]) == prefix:
                return value
        raise AssertionError(f"unexpected glab call: {args}")

    return _run


# Captured live from glab 1.89.0 against a self-hosted GitLab instance,
# 2026-09-19 — verbatim from `subprocess.run(..., capture_output=True)`, not
# transcribed by eye (spec §2.A).
#
# THE STREAM SPLIT IS THE POINT: glab puts its own one-line summary on STDERR
# and the API's diagnostic JSON on STDOUT. `_run_glab` builds GlabError from
# stderr alone, so today the body — the part that actually says *what* was
# wrong — is thrown away. Phase 3 task 4 fixes that; until then any test
# asserting the body is in `GlabError.stderr` is asserting fiction.
GLAB_STDERR_400_MISSING_REF = "glab: HTTP 400\n"
GLAB_STDOUT_400_MISSING_REF = '{"error":"ref is missing, ref is empty"}'
GLAB_STDERR_404_FILE = "glab: 404 File Not Found (HTTP 404)\n"
GLAB_STDOUT_404_FILE = '{"message":"404 File Not Found"}'
GLAB_STDERR_404_PROJECT = "glab: 404 Project Not Found (HTTP 404)\n"
GLAB_STDOUT_404_PROJECT = '{"message":"404 Project Not Found"}'
GLAB_STDERR_404_TREE = "glab: 404 invalid revision or path Not Found (HTTP 404)\n"
GLAB_STDOUT_404_TREE = '{"message":"404 invalid revision or path Not Found"}'
# An auth failure carries NO HTTP code at all — a predicate that classified by
# status code would mis-file it. glab renders this one through rich, so the real
# stderr is a box: '          \n   ERROR  \n          \n  Unauthenticated.' plus
# right-padding to the console width, then '\n\n'. The padding is
# WIDTH-DEPENDENT, so pinning it byte-for-byte would make the test pass or fail
# according to the terminal it ran in — the same fragility that makes
# tests/unit/test_run_workspace.py red on a Mac and green in CI. Only the
# load-bearing text is pinned.
GLAB_STDERR_UNAUTHENTICATED = "   ERROR  \n          \n  Unauthenticated."
GLAB_STDOUT_UNAUTHENTICATED = ""


@pytest.mark.parametrize("case", ["leaf", "index", "missing", "wrong"])
def test_admission_reads_only_the_requested_project_issue_beyond_the_scan_cap(monkeypatch, case):
    from fr.epic.guards import admission_refusal
    from fr.triage.model import TriageConfig

    from tests.unit.fakes import valid_epic_index

    data = {"iid": 10001, "state": "opened", "description": None, "author": {"username": "op"}}
    if case == "index":
        data["description"] = valid_epic_index()
    elif case == "missing":
        del data["description"]
    elif case == "wrong":
        data["iid"] = 1
    route = ("api", "projects/group%2Fsub%2Frepo/issues/10001")
    monkeypatch.setattr(_glab, "_run_glab", _fake_run_glab_factory({route: json.dumps(data)}))
    why = admission_refusal(
        RealGlabClient(host="gl.corp.com"),
        "group/sub/repo",
        10001,
        config=TriageConfig(),
        viewer="op",
    )
    if case == "leaf":
        assert not why
    elif case == "index":
        assert "trusted epic index" in why
    else:
        assert "cannot verify" in why


class TestViewIssue:
    def test_coerces_opened_state_and_plain_string_labels(self, monkeypatch):
        """GitLab's REST/CLI issue shape uses lowercase opened/closed and
        labels as a plain string array (NOT [{name: ...}] like GitHub)."""
        response = {
            "state": "opened",
            "labels": ["fr:ready", "phase:1"],
            "assignees": [{"username": "alice"}],
            "description": "the body",
        }
        monkeypatch.setattr(
            _glab,
            "_run_glab",
            _fake_run_glab_factory({("issue", "view"): json.dumps(response)}),
        )
        info = RealGlabClient().view_issue("group/proj", 42)
        assert info["state"] == "OPEN"
        assert info["labels"] == ["fr:ready", "phase:1"]
        assert info["assignees"] == ["alice"]
        assert info["body"] == "the body"

    def test_coerces_closed_state(self, monkeypatch):
        response = {"state": "closed", "labels": [], "assignees": [], "description": ""}
        monkeypatch.setattr(
            _glab,
            "_run_glab",
            _fake_run_glab_factory({("issue", "view"): json.dumps(response)}),
        )
        info = RealGlabClient().view_issue("group/proj", 42)
        assert info["state"] == "CLOSED"
        assert info["labels"] == []
        assert info["assignees"] == []
        assert info["body"] == ""


class TestListLinkedPrs:
    def test_coerces_merged_mr_to_closed(self, monkeypatch):
        response = json.dumps(
            [
                {
                    "web_url": "https://gitlab.com/group/proj/-/merge_requests/1",
                    "state": "merged",
                    "draft": False,
                    "pipeline": {"status": "success"},
                }
            ]
        )
        monkeypatch.setattr(
            _glab,
            "_run_glab",
            _fake_run_glab_factory({("api",): response}),
        )
        prs = RealGlabClient().list_linked_prs("group/proj", 42)
        assert len(prs) == 1
        assert prs[0]["state"] == "CLOSED"
        assert prs[0]["merged"] is True
        assert prs[0]["draft"] is False
        assert prs[0]["ci"] == "PASS"
        assert prs[0]["url"] == "https://gitlab.com/group/proj/-/merge_requests/1"

    def test_passes_through_opened_state(self, monkeypatch):
        response = json.dumps(
            [
                {
                    "web_url": "https://gitlab.com/group/proj/-/merge_requests/2",
                    "state": "opened",
                    "draft": True,
                    "pipeline": {"status": "running"},
                }
            ]
        )
        monkeypatch.setattr(
            _glab,
            "_run_glab",
            _fake_run_glab_factory({("api",): response}),
        )
        prs = RealGlabClient().list_linked_prs("group/proj", 42)
        assert prs[0]["state"] == "OPEN"
        assert prs[0]["merged"] is False
        assert prs[0]["draft"] is True
        assert prs[0]["ci"] == "PENDING"

    def test_missing_pipeline_maps_to_none_ci(self, monkeypatch):
        response = json.dumps(
            [{"web_url": "https://gitlab.com/g/p/-/merge_requests/3", "state": "opened"}]
        )
        monkeypatch.setattr(_glab, "_run_glab", _fake_run_glab_factory({("api",): response}))
        prs = RealGlabClient().list_linked_prs("group/proj", 42)
        assert prs[0]["ci"] == "NONE"
        assert prs[0]["draft"] is False

    def test_returns_empty_on_glab_error(self, monkeypatch):
        """Soft-fail: an unreachable MR query shouldn't blow up `fr apply`."""

        def _raise(args, **kwargs):
            raise _glab.GlabError("transient failure")

        monkeypatch.setattr(_glab, "_run_glab", _raise)
        assert RealGlabClient().list_linked_prs("group/proj", 42) == []

    def test_url_encodes_repo_for_api_path(self, monkeypatch):
        captured: list[list[str]] = []

        def fake(args: list[str], **kwargs: object) -> str:
            captured.append(args)
            return "[]"

        monkeypatch.setattr(_glab, "_run_glab", fake)
        RealGlabClient().list_linked_prs("group/subgroup/proj", 42)
        api_arg = captured[0][1]
        assert "group%2Fsubgroup%2Fproj" in api_arg
        assert "issues/42/related_merge_requests" in api_arg


class TestCoerceCIState:
    @pytest.mark.parametrize(
        ("status", "expected"),
        [
            ("success", "PASS"),
            ("failed", "FAIL"),
            ("canceled", "FAIL"),
            ("running", "PENDING"),
            ("pending", "PENDING"),
            ("created", "PENDING"),
            ("skipped", "NONE"),
            ("", "NONE"),
            ("some_unknown_future_state", "NONE"),
        ],
    )
    def test_mapping(self, status, expected):
        assert _coerce_ci_state(status) == expected


class TestEditIssueState:
    def test_closed_calls_close_issue(self, monkeypatch):
        captured: list[tuple[str, int]] = []
        monkeypatch.setattr(
            _glab,
            "close_issue",
            lambda *, repo, number, host=None: captured.append((repo, number, host)),
        )
        RealGlabClient().edit_issue_state("group/proj", 42, state="CLOSED")
        assert captured == [("group/proj", 42, None)]

    def test_open_calls_reopen_issue(self, monkeypatch):
        captured: list[tuple[str, int]] = []
        monkeypatch.setattr(
            _glab,
            "reopen_issue",
            lambda *, repo, number, host=None: captured.append((repo, number, host)),
        )
        RealGlabClient().edit_issue_state("group/proj", 42, state="OPEN")
        assert captured == [("group/proj", 42, None)]

    def test_unknown_state_raises(self):
        with pytest.raises(ValueError, match="unknown issue state"):
            RealGlabClient().edit_issue_state("group/proj", 42, state="WEIRD")


class TestCommentIssue:
    def test_uses_note_subcommand(self, monkeypatch):
        """glab's comment command is `issue note`, not `issue comment`."""
        captured: list[list[str]] = []
        monkeypatch.setattr(_glab, "_run_glab", lambda args, **kw: captured.append(args) or "")
        RealGlabClient().comment_issue("group/proj", 42, "hello")
        assert captured == [["issue", "note", "42", "--repo", "group/proj", "--message", "hello"]]


class TestThinPassThroughs:
    """create_issue / edit_issue_labels / edit_issue_body / ensure_labels
    just delegate to fr.glab's functions — cheap regression guards."""

    def test_create_issue_delegates(self, monkeypatch):
        monkeypatch.setattr(_glab, "create_issue", lambda **kw: "https://gitlab.com/g/p/-/issues/9")
        url = RealGlabClient().create_issue(
            "group/proj", title="T", body="B", labels=frozenset({"fr:ready"})
        )
        assert url == "https://gitlab.com/g/p/-/issues/9"

    def test_edit_issue_labels_delegates_to_swap(self, monkeypatch):
        captured: list[dict] = []
        monkeypatch.setattr(_glab, "swap_issue_labels", lambda **kw: captured.append(kw))
        RealGlabClient().edit_issue_labels(
            "group/proj", 42, add=frozenset({"pr-ready"}), remove=frozenset({"fr:ready"})
        )
        assert captured == [
            {
                "repo": "group/proj",
                "number": 42,
                "add": ["pr-ready"],
                "remove": ["fr:ready"],
                "host": None,
            }
        ]

    def test_edit_issue_body_delegates(self, monkeypatch):
        captured: list[dict] = []
        monkeypatch.setattr(_glab, "edit_issue_body", lambda **kw: captured.append(kw))
        RealGlabClient().edit_issue_body("group/proj", 42, "new body")
        assert captured == [{"repo": "group/proj", "number": 42, "body": "new body", "host": None}]

    def test_ensure_labels_delegates(self, monkeypatch):
        from fr.labels import LabelDef

        captured: list[dict] = []
        monkeypatch.setattr(_glab, "ensure_labels", lambda **kw: captured.append(kw))
        defs = [LabelDef("fr:ready", "0E8AE6", "queued")]
        RealGlabClient().ensure_labels("group/proj", defs)
        assert captured == [{"repo": "group/proj", "labels": defs, "host": None}]


class _CapturingGlab:
    """Records the args every `_run_glab` call receives.

    Every contents test in this file mocks `_run_glab` as
    `lambda args: <json>`, which DISCARDS `args` — which is exactly
    why gh-486 (a missing, mandatory query parameter) was invisible
    to a green suite. A test that cannot see the request cannot
    test the request. Accepts **kwargs so it survives Phase 4
    adding `host=`.
    """

    def __init__(self, result: str = "{}") -> None:
        self.calls: list[list[str]] = []
        self.result = result

    def __call__(self, args: list[str], **kwargs: object) -> str:
        self.calls.append(list(args))
        return self.result

    @property
    def endpoint(self) -> str:
        return self.calls[-1][-1]


def test_file_exists_pins_ref_on_the_contents_endpoint(monkeypatch):
    """GitLab's files endpoint REQUIRES `ref`; without it the real
    API answers 400 `{"error":"ref is missing, ref is empty"}` and
    `file_exists` reported that as "absent" (gh-486)."""
    cap = _CapturingGlab(json.dumps({"content": "eA=="}))
    monkeypatch.setattr(_glab, "_run_glab", cap)
    assert RealGlabClient().file_exists("group/proj", "docs/x.md") is True
    assert cap.endpoint == ("projects/group%2Fproj/repository/files/docs%2Fx.md?ref=HEAD")


class TestContentsApi:
    def test_a_ref_read_names_the_ref(self, monkeypatch):
        """l-tests-r2: a read at `fr` names that ref, never the default HEAD."""
        cap = _CapturingGlab(json.dumps({"content": "eA=="}))
        monkeypatch.setattr(_glab, "_run_glab", cap)
        assert RealGlabClient().file_exists("group/proj", "docs/x.md", ref="fr/x") is True
        assert cap.endpoint == "projects/group%2Fproj/repository/files/docs%2Fx.md?ref=fr%2Fx"
        cap.result = json.dumps([{"name": "01.yaml"}])
        assert RealGlabClient().list_dir("group/proj", "docs/plan", ref="fr/x") == ["01.yaml"]
        assert cap.endpoint == ("projects/group%2Fproj/repository/tree?path=docs%2Fplan&ref=fr%2Fx")

    def test_file_exists_true_on_success(self, monkeypatch):
        cap = _CapturingGlab(json.dumps({"content": "eA=="}))
        monkeypatch.setattr(_glab, "_run_glab", cap)
        assert RealGlabClient().file_exists("group/proj", "docs/x.md") is True
        assert cap.endpoint == "projects/group%2Fproj/repository/files/docs%2Fx.md?ref=HEAD"

    def test_file_exists_false_on_error(self, monkeypatch):
        cap = _CapturingGlab()

        def _raise(args, **kwargs):
            cap(args, **kwargs)
            raise _glab.GlabError(GLAB_STDERR_404_FILE.strip(), stderr=GLAB_STDERR_404_FILE)

        monkeypatch.setattr(_glab, "_run_glab", _raise)
        assert RealGlabClient().file_exists("group/proj", "docs/missing.md") is False
        assert cap.endpoint == ("projects/group%2Fproj/repository/files/docs%2Fmissing.md?ref=HEAD")

    def test_file_exists_is_false_on_a_real_404(self, monkeypatch):
        def _raise(args, **kwargs):
            raise _glab.GlabError(
                "glab: 404 File Not Found (HTTP 404)", stderr=GLAB_STDERR_404_FILE
            )

        monkeypatch.setattr(_glab, "_run_glab", _raise)
        assert RealGlabClient().file_exists("group/proj", "docs/missing.md") is False

    def test_file_exists_raises_on_a_bad_request(self, monkeypatch):
        """gh-486: a 400 read as "absent" is a WRONG ANSWER, not a safe
        default. The caller must be able to tell them apart — and, now
        that T4 folds both streams into the message, see the API's own
        diagnostic rather than a bare status code."""

        def _raise(args, **kwargs):
            raise _glab.GlabError(
                f"{GLAB_STDERR_400_MISSING_REF.strip()} — {GLAB_STDOUT_400_MISSING_REF}",
                stderr=GLAB_STDERR_400_MISSING_REF,
                stdout=GLAB_STDOUT_400_MISSING_REF,
            )

        monkeypatch.setattr(_glab, "_run_glab", _raise)
        with pytest.raises(_glab.GlabError) as exc:
            RealGlabClient().file_exists("group/proj", "docs/x.md")
        assert "ref is missing" in str(exc.value)

    def test_read_file_pins_ref_on_the_contents_endpoint(self, monkeypatch):
        """GitLab's files endpoint REQUIRES `ref` (gh-486) — read_file
        must send it too, same as file_exists."""
        import base64

        encoded = base64.b64encode(b"hello world").decode("ascii")
        cap = _CapturingGlab(json.dumps({"content": encoded, "encoding": "base64"}))
        monkeypatch.setattr(_glab, "_run_glab", cap)
        assert RealGlabClient().read_file("group/proj", "docs/x.md") == "hello world"
        assert cap.endpoint == "projects/group%2Fproj/repository/files/docs%2Fx.md?ref=HEAD"

    def test_read_file_decodes_base64_content(self, monkeypatch):
        import base64

        encoded = base64.b64encode(b"hello world").decode("ascii")
        cap = _CapturingGlab(json.dumps({"content": encoded, "encoding": "base64"}))
        monkeypatch.setattr(_glab, "_run_glab", cap)
        assert RealGlabClient().read_file("group/proj", "docs/x.md") == "hello world"
        assert cap.endpoint == "projects/group%2Fproj/repository/files/docs%2Fx.md?ref=HEAD"

    def test_list_dir_pins_ref_on_the_tree_endpoint(self, monkeypatch):
        """Live-proven 2026-09-19 (spec §2.A, P2.T2.S1) that ref=HEAD
        returns identical entries on gitlab.internal.example — kept for
        the same reason as the contents endpoints (gh-486)."""
        response = json.dumps(
            [
                {"name": "01.yaml", "type": "blob"},
                {"name": "02.yaml", "type": "blob"},
            ]
        )
        cap = _CapturingGlab(response)
        monkeypatch.setattr(_glab, "_run_glab", cap)
        assert RealGlabClient().list_dir("group/proj", "docs/plan") == ["01.yaml", "02.yaml"]
        assert cap.endpoint == "projects/group%2Fproj/repository/tree?path=docs%2Fplan&ref=HEAD"

    def test_list_dir_returns_names(self, monkeypatch):
        response = json.dumps(
            [
                {"name": "01.yaml", "type": "blob"},
                {"name": "02.yaml", "type": "blob"},
            ]
        )
        cap = _CapturingGlab(response)
        monkeypatch.setattr(_glab, "_run_glab", cap)
        assert RealGlabClient().list_dir("group/proj", "docs/plan") == ["01.yaml", "02.yaml"]
        assert cap.endpoint == "projects/group%2Fproj/repository/tree?path=docs%2Fplan&ref=HEAD"

    def test_list_dir_empty_on_error(self, monkeypatch):
        cap = _CapturingGlab()

        def _raise(args, **kwargs):
            cap(args, **kwargs)
            raise _glab.GlabError(GLAB_STDERR_404_TREE.strip(), stderr=GLAB_STDERR_404_TREE)

        monkeypatch.setattr(_glab, "_run_glab", _raise)
        assert RealGlabClient().list_dir("group/proj", "docs/missing") == []
        assert cap.endpoint == "projects/group%2Fproj/repository/tree?path=docs%2Fmissing&ref=HEAD"

    def test_list_dir_is_empty_on_a_real_404(self, monkeypatch):
        def _raise(args, **kwargs):
            raise _glab.GlabError(
                "glab: 404 invalid revision or path Not Found (HTTP 404)",
                stderr=GLAB_STDERR_404_TREE,
            )

        monkeypatch.setattr(_glab, "_run_glab", _raise)
        assert RealGlabClient().list_dir("group/proj", "docs/missing") == []

    def test_list_dir_raises_on_a_bad_request(self, monkeypatch):
        """Same asymmetry as file_exists: a 400 must not be mistaken for
        an empty directory (gh-486), and the message carries the API's
        own diagnostic once T4 folds both streams."""

        def _raise(args, **kwargs):
            raise _glab.GlabError(
                f"{GLAB_STDERR_400_MISSING_REF.strip()} — {GLAB_STDOUT_400_MISSING_REF}",
                stderr=GLAB_STDERR_400_MISSING_REF,
                stdout=GLAB_STDOUT_400_MISSING_REF,
            )

        monkeypatch.setattr(_glab, "_run_glab", _raise)
        with pytest.raises(_glab.GlabError) as exc:
            RealGlabClient().list_dir("group/proj", "docs/x")
        assert "ref is missing" in str(exc.value)


class TestPrStatusByUrl:
    """`glab mr view` does NOT take a bare URL (its usage is `{<id> |
    <branch>}` per its own `--help`, verified directly against the
    installed binary) — the adapter must parse the MR url into (repo, iid)
    itself first, then call `glab mr view <iid> -R <repo>`."""

    def test_parses_url_and_calls_mr_view_by_iid(self, monkeypatch):
        captured: list[list[str]] = []

        def fake(args: list[str], **kwargs: object) -> str:
            captured.append(args)
            return json.dumps({"state": "opened", "draft": False})

        monkeypatch.setattr(_glab, "_run_glab", fake)
        result = RealGlabClient().pr_status_by_url(
            "https://gitlab.com/group/proj/-/merge_requests/7"
        )
        assert result == {"state": "OPEN", "draft": False}
        assert captured == [["mr", "view", "7", "--repo", "group/proj", "--output", "json"]]

    def test_nested_group_url(self, monkeypatch):
        captured: list[list[str]] = []

        def fake(args: list[str], **kwargs: object) -> str:
            captured.append(args)
            return json.dumps({"state": "opened", "draft": False})

        monkeypatch.setattr(_glab, "_run_glab", fake)
        RealGlabClient().pr_status_by_url(
            "https://gitlab.com/group/subgroup/proj/-/merge_requests/3"
        )
        assert captured[0][:5] == ["mr", "view", "3", "--repo", "group/subgroup/proj"]

    def test_merged_state(self, monkeypatch):
        monkeypatch.setattr(
            _glab, "_run_glab", lambda args, **kw: json.dumps({"state": "merged", "draft": False})
        )
        result = RealGlabClient().pr_status_by_url(
            "https://gitlab.com/group/proj/-/merge_requests/7"
        )
        assert result == {"state": "MERGED", "draft": False}

    def test_closed_unmerged_state(self, monkeypatch):
        monkeypatch.setattr(
            _glab, "_run_glab", lambda args, **kw: json.dumps({"state": "closed", "draft": False})
        )
        result = RealGlabClient().pr_status_by_url(
            "https://gitlab.com/group/proj/-/merge_requests/7"
        )
        assert result == {"state": "CLOSED", "draft": False}

    def test_returns_none_on_error(self, monkeypatch):
        def _raise(args, **kwargs):
            raise _glab.GlabError("not found")

        monkeypatch.setattr(_glab, "_run_glab", _raise)
        assert (
            RealGlabClient().pr_status_by_url("https://gitlab.com/group/proj/-/merge_requests/999")
            is None
        )

    def test_returns_none_on_unparseable_url(self):
        assert RealGlabClient().pr_status_by_url("https://example.com/not/an/mr") is None


class TestHostThreading:
    """`RealGlabClient(host=...)` must reach EVERY glab call it makes — a
    method that forgets is a method that silently talks to gitlab.com
    (gh-486; spec §4.C)."""

    def test_the_client_carries_its_host_into_every_call(self, monkeypatch):
        cap = _CapturingGlab(json.dumps({"content": "eA=="}))
        hosts: list[str | None] = []

        def _spy(args, *, host=None):
            hosts.append(host)
            return cap(args)

        monkeypatch.setattr(_glab, "_run_glab", _spy)
        c = RealGlabClient(host="gl.corp.com")
        c.file_exists("g/p", "x.md")
        c.comment_issue("g/p", 1, "hi")
        assert hosts == ["gl.corp.com", "gl.corp.com"]

    def test_no_host_is_the_default(self, monkeypatch):
        """Every existing caller constructs RealGlabClient() — that must
        keep passing host=None, so glab's own resolution still applies."""
        hosts: list[str | None] = []

        def _spy(args, *, host=None):
            hosts.append(host)
            return "{}"

        monkeypatch.setattr(_glab, "_run_glab", _spy)
        RealGlabClient().comment_issue("g/p", 1, "hi")
        assert hosts == [None]

    @pytest.mark.parametrize(
        "call",
        [
            lambda c: c.file_exists("g/p", "x.md"),
            lambda c: c.list_dir("g/p", "docs"),
            lambda c: c.read_file("g/p", "x.md"),
            lambda c: c.comment_issue("g/p", 1, "hi"),
            lambda c: c.list_linked_prs("g/p", 1),
            lambda c: c.pr_status_by_url("https://gl.corp.com/g/p/-/merge_requests/1"),
        ],
        ids=[
            "file_exists",
            "list_dir",
            "read_file",
            "comment_issue",
            "list_linked_prs",
            "pr_status_by_url",
        ],
    )
    def test_every_direct_api_call_carries_the_host(self, monkeypatch, call):
        hosts: list[str | None] = []

        def _spy(args, *, host=None):
            hosts.append(host)
            if "related_merge_requests" in " ".join(args):
                return "[]"  # this one parses a LIST, not an object
            return json.dumps({"content": "eA==", "state": "opened", "draft": False})

        monkeypatch.setattr(_glab, "_run_glab", _spy)
        call(RealGlabClient(host="gl.corp.com"))
        assert hosts == ["gl.corp.com"]

    @pytest.mark.parametrize(
        ("helper", "call"),
        [
            (
                "create_issue",
                lambda c: c.create_issue("g/p", title="t", body="b", labels=frozenset()),
            ),
            (
                "swap_issue_labels",
                lambda c: c.edit_issue_labels("g/p", 1, add=frozenset({"a"}), remove=frozenset()),
            ),
            ("close_issue", lambda c: c.edit_issue_state("g/p", 1, state="CLOSED")),
            ("reopen_issue", lambda c: c.edit_issue_state("g/p", 1, state="OPEN")),
            ("edit_issue_body", lambda c: c.edit_issue_body("g/p", 1, "b")),
            ("ensure_labels", lambda c: c.ensure_labels("g/p", ["fr:ready"])),
            ("view_issue", lambda c: c.view_issue("g/p", 1)),
        ],
    )
    def test_every_delegating_method_forwards_the_host(self, monkeypatch, helper, call):
        """The write methods go through `fr.glab`'s helpers rather than
        `_run_glab` directly, so they need their own witness."""
        seen: list[str | None] = []

        def _spy(*args, **kw):
            seen.append(kw.get("host"))
            return {} if helper == "view_issue" else ""

        monkeypatch.setattr(_glab, helper, _spy)
        call(RealGlabClient(host="gl.corp.com"))
        assert seen == ["gl.corp.com"]


@pytest.mark.parametrize(
    ("title", "draft", "expected"),
    [
        ("Draft: fix the gate", True, "fix the gate"),
        ("[Draft] fix the gate", True, "fix the gate"),
        ("Draft: fix the gate", False, "Draft: fix the gate"),
        ("fix the gate", True, "fix the gate"),
    ],
)
def test_open_pr_identity_reports_a_draft_by_its_flag_and_the_title_fr_asked_for(
    monkeypatch, title, draft, expected
):
    mr = {
        "iid": 4,
        "state": "opened",
        "source_project_id": 7,
        "target_project_id": 7,
        "source_branch": "feat/x",
        "web_url": "https://gl.corp.com/g/p/-/merge_requests/4",
        "sha": "abc",
        "target_branch": "main",
        "draft": draft,
        "title": title,
        "description": "body",
    }

    def _run(args: list[str], **kwargs: object) -> str:
        assert args[0] == "api"
        return json.dumps([mr] if args[1].endswith("&page=1") else [])

    monkeypatch.setattr(_glab, "_run_glab", _run)
    found = RealGlabClient(host="gl.corp.com").open_pr_identity("g/p", "feat/x")
    assert found is not None
    assert (found["draft"], found["title"]) == (draft, expected)


# ------------------------------------------------------------- pr_view (gh#2094)

_VIEW_ROUTE = ("api", "projects/group%2Fsub%2Frepo/merge_requests/9")
_VIEW = {
    "iid": 9, "state": "opened", "draft": False, "sha": "b" * 40, "source_branch": "feat/x",
    "target_branch": "main", "source_project_id": 3, "target_project_id": 3,
    "has_conflicts": False, "merge_status": "can_be_merged",
    "detailed_merge_status": "mergeable", "merge_commit_sha": None, "squash_commit_sha": None,
    "title": "t", "description": None, "labels": ["gate:tester"],
}  # fmt: skip


def _view(monkeypatch: pytest.MonkeyPatch, **over: object) -> dict:
    data = {k: v for k, v in {**_VIEW, **over}.items() if v is not ...}
    monkeypatch.setattr(_glab, "_run_glab", _fake_run_glab_factory({_VIEW_ROUTE: json.dumps(data)}))
    return RealGlabClient(host="gl.corp.com").pr_view("group/sub/repo", 9)


def test_pr_view_reads_a_nested_projects_mr_with_its_exact_head(monkeypatch) -> None:
    assert _view(monkeypatch) == {
        "state": "OPEN", "draft": False, "head_oid": "b" * 40, "head_ref": "feat/x",
        "base_ref": "main", "mergeable": "MERGEABLE", "merge_state": "CLEAN", "merge_commit": "",
        "title": "t", "body": "", "labels": ["gate:tester"], "head_repo": "group/sub/repo",
    }  # fmt: skip


@pytest.mark.parametrize(
    ("raw", "state"),
    [("merged", "MERGED"), ("closed", "CLOSED"), ("locked", "CLOSED"), ("opened", "OPEN")],
)
def test_pr_view_never_reads_a_closed_mr_as_merged(monkeypatch, raw: str, state: str) -> None:
    assert _view(monkeypatch, state=raw)["state"] == state


@pytest.mark.parametrize(
    ("over", "want"),
    [
        ({"merge_commit_sha": "c" * 40, "squash_commit_sha": "d" * 40}, "c" * 40),
        ({"squash_commit_sha": "d" * 40}, "d" * 40),
    ],
)
def test_pr_view_names_the_commit_that_landed(monkeypatch, over: dict, want: str) -> None:
    assert _view(monkeypatch, state="merged", **over)["merge_commit"] == want


@pytest.mark.parametrize(
    ("over", "want"),
    [
        ({"has_conflicts": True}, ("CONFLICTING", "DIRTY")),
        ({"detailed_merge_status": "conflict"}, ("CONFLICTING", "DIRTY")),
        ({"detailed_merge_status": "ci_still_running"}, ("MERGEABLE", "UNKNOWN")),
        (
            {"merge_status": "unchecked", "detailed_merge_status": "unchecked"},
            ("UNKNOWN", "UNKNOWN"),
        ),
        ({"merge_status": ..., "detailed_merge_status": ...}, ("UNKNOWN", "UNKNOWN")),
    ],
)
def test_pr_view_says_unknown_until_gitlab_has_checked(monkeypatch, over: dict, want) -> None:
    view = _view(monkeypatch, **over)
    assert (view["mergeable"], view["merge_state"]) == want


@pytest.mark.parametrize("source", [4, None], ids=["fork", "deleted-fork"])
def test_pr_view_never_names_a_forks_head_as_the_repos(monkeypatch, source: int | None) -> None:
    assert _view(monkeypatch, source_project_id=source)["head_repo"] == ""


@pytest.mark.parametrize(
    "over",
    [{"sha": None}, {"sha": "abc"}, {"iid": 8}, {"state": "odd"}, {"target_branch": ""},
     {"draft": None}, {"labels": "gate:x"}, {"source_project_id": ...}],
    ids=lambda o: next(iter(o)) + repr(next(iter(o.values()))),
)  # fmt: skip
def test_pr_view_refuses_an_answer_it_cannot_read(monkeypatch, over: dict) -> None:
    with pytest.raises(_glab.GlabError):
        _view(monkeypatch, **over)


def test_pr_view_reads_a_missing_label_set_as_unread(monkeypatch) -> None:
    assert _view(monkeypatch, labels=...)["labels"] is None
