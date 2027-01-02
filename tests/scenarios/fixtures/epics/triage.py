"""Exercise the installed triage CLI with a recording, entirely offline forge.

Pass a new directory to retain the two PR windows' HTML and the covered case.
"""

import base64
import contextlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml
from fr.cli import app
from fr.commands import triage_cmd
from fr.issue_relations import ChildState, IssueState, QualifiedIssue
from fr.triage.errors import ForgeError
from fr.triage.model import FACTS_SCHEMA
from typer.testing import CliRunner

REPO = "example/payments"
FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "triage"
ISSUE = json.loads((FIXTURES / "super-fr-issues.json").read_text())[0]
PR = next(
    p
    for p in json.loads((FIXTURES / "super-fr-prs.json").read_text())
    if p["closingIssuesReferences"]
)


def issue(number, title, *, state="OPEN", **fields):
    return {
        **ISSUE,
        "number": number,
        "state": state,
        "title": title,
        "labels": [],
        "body": "",
        "url": f"https://github.com/{REPO}/issues/{number}",
        "author": {"login": "operator"},
        "authorAssociation": "MEMBER",
        **fields,
    }


def epic(slug, rows=()):
    data = {
        "slug": slug,
        "sub_features": [
            {"id": sid, "issue": f"#{number}", "needs": needs} for sid, number, needs in rows
        ],
    }
    token = base64.b64encode(json.dumps(data).encode()).decode()
    return f"<!-- fr-epic:{slug} -->\n<!-- fr-epic-data: {token} -->\n<!-- /fr-epic -->"


class OfflineForge:
    def __init__(self):
        self.details = []
        self.windows = []
        self.issues = [
            issue(
                1189,
                "Reopened payment epic",
                nativeChildCount=4,
                body=epic(
                    "payments",
                    [
                        ("S1", 1191, []),
                        ("S2", 1192, ["S1", "S3"]),
                        ("S3", 1190, []),
                    ],
                ),
            ),
            issue(1191, "Open prerequisite", nativeParent=f"{REPO}#1189"),
            issue(1192, "Open dependent", nativeParent=f"{REPO}#1189"),
            issue(1193, "Unindexed native extra", nativeParent=f"{REPO}#1189"),
            issue(1201, "Open under a closed parent", nativeParent=f"{REPO}#1200"),
            issue(1300, "All closed", nativeChildCount=1, body=epic("all-closed")),
            issue(1301, "Known empty", body=epic("empty")),
            issue(1302, "Unavailable membership", body=epic("unavailable")),
            issue(1303, "No matching feature", body=epic("unranked-epic")),
            issue(1305, "Unknown child state", nativeChildCount=1),
        ]
        unrelated = {**PR, "state": "MERGED", "closingIssuesReferences": []}
        self.prs = [{**unrelated, "number": n} for n in range(1600, 1400, -1)] + [
            {
                **unrelated,
                "number": 1195,
                "title": "Historic merge",
                "author": {"login": "operator"},
                "url": f"https://github.com/{REPO}/pull/1195",
                "closingIssuesReferences": [
                    {
                        "number": 1189,
                        "repository": {"owner": {"login": "example"}, "name": "payments"},
                    },
                ],
            }
        ]

    def list_issues(self, *, repo, state, limit, **kwargs):
        assert repo == REPO
        return self.issues[:limit] if state == "open" else []

    def list_sub_issues(self, *, repo, number):
        assert repo == REPO
        self.details.append(number)
        if number == 1302:
            raise ForgeError("native child list is unavailable")
        children = {
            1189: [(1190, "closed"), (1191, "open"), (1192, "open"), (1193, "open")],
            1200: [(1201, "open")],
            1300: [(1304, "closed")],
            1301: [],
            1303: [],
            1305: [(1306, "unknown")],
        }
        return tuple(
            ChildState(QualifiedIssue(repo, n), IssueState(state)) for n, state in children[number]
        )

    def view_issue(self, *, repo, number):
        assert repo == REPO and number == 1200
        return issue(number, "Closed parent", state="CLOSED")

    def list_prs(self, *, repo, state, limit):
        assert repo == REPO and state == "all"
        self.windows.append(limit)
        return self.prs[:limit]

    def list_open_prs(self, **kwargs):
        return []

    def list_merged_prs_by_label(self, **kwargs):
        return []

    def list_label_names(self, **kwargs):
        return []

    def viewer_login(self):
        return "operator"

    def repo_visibility(self, repo):
        assert repo == REPO
        return "public"

    def read_file_at_ref(self, **kwargs):
        raise ForgeError("Not Found (HTTP 404)")


def run(state, command, *args):
    argv = ["triage", command, "--repo", REPO, "--dir", str(state), *args]
    result = CliRunner().invoke(app, argv)
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    assert result.exit_code == 0, (argv, result.exit_code, result.output)
    return result.stdout


def chart_clone(path):
    """A clone of REPO whose fetched default branch holds no chart, for Roadmap to read."""
    path.mkdir()
    who = ("-c", "user.name=f", "-c", "user.email=f@example.com", "-c", "commit.gpgsign=false")
    for args in (
        ("init", "-q", "-b", "main"),
        (*who, "commit", "-q", "--allow-empty", "-m", "main"),
        ("remote", "add", "origin", f"https://github.com/{REPO}.git"),
        ("update-ref", "refs/remotes/origin/main", "HEAD"),
        ("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"),
    ):
        subprocess.run(["git", *args], cwd=path, check=True)


def render(state):
    with contextlib.chdir(state.parent / "clone"):
        run(state, "overview")
    run(state, "operations", "--refresh", "0")
    names = ("issues.html", "overview.html", "operations.html", "roadmap.html")
    return ((state / name).read_text() for name in names)


def card(roadmap, title):
    """The Roadmap card titled *title*, and its counts line."""
    for found in re.findall(r"<article .*?</article>", roadmap, re.S):
        if f"<h4>{title}</h4>" in found:
            return found, re.search(r'<span class="counts">(.*?)</span>', found)[1]
    raise AssertionError(f"no Roadmap card {title}")


def main(root):
    root.mkdir()
    os.environ.update(
        FR_HOST_ID="0000000000000001",
        GIT_ALLOW_PROTOCOL="",
        GIT_CEILING_DIRECTORIES=str(root.parent),
    )
    os.chdir(root)  # no product checkout, no real scope or placement state
    chart_clone(root / "clone")
    forge = OfflineForge()
    triage_cmd.make_forge = lambda: forge
    triage_cmd.make_visibility_client = lambda: forge
    triage_cmd.state_repo_prompt = lambda: None
    triage_cmd.state_clone = lambda target: None  # explicitly local fixture, no state-ref I/O
    judgements = {
        "schema": 18,
        "tiers": [{"n": 1, "title": "Payments"}],
        "issues": {f"payments#{n}": {"tier": 1, "cx": "S"} for n in (1189, 1191, 1192)},
        "features": [
            {"rank": n, "title": title, "epic": f"payments#{epic_num}"}
            for n, title, epic_num in (
                (1, "Payment children", 1189),
                (2, "Unavailable group", 1302),
                (3, "Known empty group", 1301),
                (4, "Unknown state group", 1305),
            )
        ],
        "batches": [
            {"id": "prerequisite", "title": "Prerequisite", "ids": ["payments#1191"], "wave": 1},
            {"id": "dependent", "title": "Dependent", "ids": ["payments#1192"], "wave": 2},
        ],
    }
    for window in (200, 1000):
        state = root / str(window)
        state.mkdir()
        path = state / "judgements.yaml"
        path.write_text(yaml.safe_dump(judgements))
        run(state, "collect", "--pr-limit", str(window))
        assert forge.details == [1189, 1200, 1300, 1301, 1302, 1303, 1305], forge.details
        forge.details.clear()
        data = json.loads((state / "facts.json").read_text())
        assert data["schema"] == FACTS_SCHEMA
        parent = next(i for i in data["issues"] if i["number"] == 1189)
        assert parent["state"] == "open"
        assert [p["number"] for p in parent["prs"]] == ([1195] if window == 1000 else [])
        check = json.loads(run(state, "check", "--json"))
        assert not check["settled"]
        assert check["closed_parents_with_open_children"] == {f"{REPO}#1200": [f"{REPO}#1201"]}
        assert check["parents_with_all_children_closed"] == [f"{REPO}#1300"]
        assert check["open_epics_without_feature"] == [f"{REPO}#1300", f"{REPO}#1303"]
        text = run(state, "check")
        for name in (
            "closed parents with open children",
            "parents with all children closed",
            "open epics without a feature",
        ):
            assert name in text, text
        issues, overview, batches, roadmap = render(state)
        parent_row = re.search(r'<details class="row"[^>]*data-key="payments#1189"[^>]*>', issues)
        assert parent_row and 'data-f-stage="backlog"' in parent_row[0]
        native_group, counts = card(roadmap, "Payment children")
        assert "payments#1193" in native_group and counts == "1 closed, 3 open"
        assert card(roadmap, "Unavailable group")[1] == "child list not collected"
        # an open epic with no children, its repo's charts read
        assert 'class="pill prog-awaiting-design"' in card(roadmap, "Known empty group")[0]
        unknown, counts = card(roadmap, "Unknown state group")
        assert "payments#1306" in unknown and counts == "1 unknown"
        for page in (overview, batches):
            assert page.count("Epic order warning") == 1
            assert f"{REPO}#1192 needs {REPO}#1191 still open" in page
        assert path.read_text() == yaml.safe_dump(judgements)
    assert forge.windows == [200, 1000]

    covered = root / "covered"
    covered.mkdir()
    (covered / "facts.json").write_bytes((root / "1000" / "facts.json").read_bytes())
    judgements["batches"][1]["after"] = ["prerequisite"]
    (covered / "judgements.yaml").write_text(yaml.safe_dump(judgements))
    _, overview, batches, _ = render(covered)
    assert "Epic order warning" not in overview and "Epic order warning" not in batches
    pages = root / "1000"
    print(f"offline epic triage: {pages / 'issues.html'} and {pages / 'operations.html'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
