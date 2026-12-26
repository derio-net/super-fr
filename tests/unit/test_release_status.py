"""`fr release status` — R21 (spec 2026-10-14-exit-gates §G).

Every PR merged since the last FINAL tag (`^v\\d+\\.\\d+\\.\\d+$`; an RC tag never
counts) that still carries `gate:tester` or `gate:devops` without the matching
`gate:<g>-passed` waits, with its gate and owed rows. The forge is faked; the tags come
from a temp git repo, never this checkout.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts import trigger
from fr.cli import app
from fr.commands import release_cmd
from fr.release_status import (
    FINAL_TAG_RE,
    ReleaseStatus,
    Waiting,
    last_final_tag,
    release_status,
)
from typer.testing import CliRunner

from tests.unit.placement_product import Product, _home, quiet
from tests.unit.test_triage_ledger_quiet import quiet_feature

REPO = "derio-net/super-fr"


class FakeForge:
    def __init__(self, prs: list[dict[str, Any]], labels: dict[int, list[str]]) -> None:
        self.prs = prs
        self.label_map = labels
        self.viewed: list[int] = []

    def merged_prs(self) -> list[dict[str, Any]]:
        return self.prs

    def labels(self, number: int) -> list[str]:
        self.viewed.append(number)
        return self.label_map[number]

    def vouched_passes(self, number: int) -> tuple[str, ...]:
        """Every pass label counts, unless the PR is in `swapped` (R7)."""
        from fr.labels import post_merge_passes

        return () if number in self.swapped else post_merge_passes(self.label_map[number])

    swapped: frozenset[int] = frozenset()


def _pr(n: int, merged_at: str, branch: str = "") -> dict[str, Any]:
    return {
        "number": n,
        "title": f"PR {n}",
        "url": f"https://github.com/{REPO}/pull/{n}",
        "mergedAt": merged_at,
        "headRefName": branch or f"feat/{n}",
    }


# -- the pure engine -------------------------------------------------------------


def test_the_last_final_tag_ignores_rc_and_foreign_tags_and_orders_by_version() -> None:
    tags = ["v5.9.0", "v5.10.0", "v5.11.0-rc.1", "v5.11.0-rc.2", "vnext", "5.12.0", "v5.10.0x"]
    assert last_final_tag(tags) == "v5.10.0"
    assert last_final_tag(["v1.0.0-rc.1"]) is None
    assert last_final_tag([]) is None
    assert FINAL_TAG_RE.match("v1.2.3") and not FINAL_TAG_RE.match("v1.2.3-rc.1")


def test_only_prs_merged_since_the_last_final_with_an_unpassed_gate_wait() -> None:
    forge = FakeForge(
        [
            _pr(1, "2026-10-01T00:00:00Z"),  # before the tag: never read
            _pr(2, "2026-10-03T00:00:00Z"),  # gate:tester held
            _pr(3, "2026-10-03T01:00:00Z"),  # gate:tester passed
            _pr(4, "2026-10-03T02:00:00Z"),  # no gate
            _pr(5, "2026-10-03T03:00:00Z"),  # devops held, tester passed
            _pr(6, "2026-10-03T04:00:00Z"),  # gate:tests is pre-merge: never waits
        ],
        {
            1: ["gate:tester"],
            2: ["gate:tester", "verification:live"],
            3: ["gate:tester-passed"],
            4: [],
            5: ["gate:devops", "gate:tester-passed"],
            6: ["gate:tests"],
        },
    )
    status = release_status(
        repo=REPO,
        last_final="v5.26.0",
        since="2026-10-02T00:00:00+00:00",
        forge=forge,
        owed_rows=lambda branch: {"tester": ("row-a",)} if branch == "feat/2" else {},
    )

    assert [w.number for w in status.waiting] == [2, 5]
    assert status.waiting[0].gates == ("tester",)
    assert status.waiting[0].owed_rows == {"tester": ("row-a",)}
    assert status.waiting[1].gates == ("ops-post",)  # an old label reads as the new (R29b)
    assert status.waiting[1].owed_rows == {"ops-post": ()}
    assert 1 not in forge.viewed


def test_a_pass_label_that_does_not_count_holds_its_gate_with_its_hold_label_gone() -> None:
    """R8: a session swapped `gate:tester` for `gate:tester-passed` by hand; with no comment
    the pass does not count, so the PR waits on tester."""
    forge = FakeForge([_pr(3, "2026-10-03T01:00:00Z")], {3: ["gate:tester-passed"]})
    forge.swapped = frozenset({3})
    status = release_status(repo=REPO, last_final="v5.26.0", since="2026-10-02T00:00:00+00:00",
                            forge=forge, owed_rows=lambda b: {})  # fmt: skip
    assert [(w.number, w.gates) for w in status.waiting] == [(3, ("tester",))]
    forge.swapped = frozenset()
    status = release_status(repo=REPO, last_final="v5.26.0", since="2026-10-02T00:00:00+00:00",
                            forge=forge, owed_rows=lambda b: {})  # fmt: skip
    assert status.waiting == ()


def test_with_no_final_tag_every_merged_pr_counts() -> None:
    forge = FakeForge([_pr(1, "2020-01-01T00:00:00Z")], {1: ["gate:devops"]})
    status = release_status(
        repo=REPO, last_final=None, since=None, forge=forge, owed_rows=lambda b: None
    )
    assert [w.number for w in status.waiting] == [1]
    assert status.waiting[0].owed_rows is None  # unreadable rows say so, never "none owed"


def test_the_json_shape_is_pinned() -> None:
    status = ReleaseStatus(
        repo=REPO,
        last_final="v5.26.0",
        since="2026-10-02T00:00:00+00:00",
        waiting=(
            Waiting(
                number=2,
                title="PR 2",
                url="u",
                merged_at="2026-10-03T00:00:00Z",
                gates=("tester",),
                owed_rows={"tester": ("row-a",)},
            ),
        ),
    )
    assert status.to_json() == {
        "schema": 1,
        "repo": REPO,
        "last_final": "v5.26.0",
        "since": "2026-10-02T00:00:00+00:00",
        "waiting": [
            {
                "number": 2,
                "title": "PR 2",
                "url": "u",
                "merged_at": "2026-10-03T00:00:00Z",
                "gates": ["tester"],
                "final": [],  # gates-and-queue R36b: additive, schema 1 stays
                "owed_rows": {"tester": ["row-a"]},
            }
        ],
        "warnings": [],
        "closeout_only": [],
    }


# -- the CLI ------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("x\n")
    _git(repo, "add", "-A")
    env_date = {
        "GIT_COMMITTER_DATE": "2026-10-02T00:00:00Z",
        "GIT_AUTHOR_DATE": "2026-10-02T00:00:00Z",
    }
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.invalid",
            "commit",
            "-q",
            "-m",
            "b",
        ],
        cwd=repo,
        check=True,
        capture_output=True,
        env={**__import__("os").environ, **env_date},
    )
    _git(repo, "tag", "v5.26.0")
    _git(repo, "tag", "v5.27.0-rc.1")
    monkeypatch.chdir(repo)
    return repo


class FakeClient:
    def __init__(self, prs: list[dict[str, Any]], labels: dict[int, list[str]]) -> None:
        self._prs, self._labels = prs, labels
        self.calls: list[tuple[str, Any]] = []

    def list_prs(self, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
        self.calls.append(("list_prs", (repo, state, limit)))
        return self._prs

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self.calls.append(("pr_view", number))
        return {"state": "MERGED", "labels": self._labels[number], "head_oid": f"{number:040x}"}

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        """No typed obligation was published on these PRs (§D); fr passed each gate whose
        pass label the PR carries, unless the PR is in `swapped` (R7)."""
        from fr.labels import post_merge_passes

        if number in self.swapped:
            return []
        passes = post_merge_passes(self._labels[number])
        return [{"body": f"<!-- fr:gate-pass {p[5:-7]} -->", "author": "operator",
                 "association": "MEMBER"} for p in passes]  # fmt: skip

    def read_file(self, repo: str, path: str) -> str:
        raise RuntimeError("HTTP 404: Not Found")  # no settings: forge.comments is on

    swapped: frozenset[int] = frozenset()

    def label_events(self, repo: str, number: int) -> list[dict[str, Any]]:
        """Every label added by `operator`, a writer (review t8-a2)."""
        return [{"event": "labeled", "label": n, "actor": "operator",
                 "created_at": "2026-10-03T00:00:00Z"} for n in self._labels[number]]  # fmt: skip

    def repo_permission(self, repo: str, login: str) -> str:
        return "write" if login == "operator" else "read"


def _install(monkeypatch: pytest.MonkeyPatch, client: Any) -> None:
    monkeypatch.setattr(release_cmd, "client_for_target", lambda *a: client)
    monkeypatch.setattr(release_cmd, "owed_rows_reader", lambda root: lambda branch: {})


def test_status_json_lists_the_waiting_prs_since_the_last_final_tag(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeClient(
        [_pr(7, "2026-10-03T00:00:00Z"), _pr(6, "2026-10-01T00:00:00Z")],
        {7: ["gate:tester"], 6: ["gate:tester"]},
    )
    _install(monkeypatch, client)

    result = CliRunner().invoke(app, ["release", "status", "--json", "--repo", REPO])

    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["last_final"] == "v5.26.0"
    assert [w["number"] for w in data["waiting"]] == [7]
    assert data["waiting"][0]["gates"] == ["tester"]
    assert ("pr_view", 6) not in client.calls


def test_status_text_says_when_nothing_waits(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install(monkeypatch, FakeClient([_pr(7, "2026-10-03T00:00:00Z")], {7: ["gate:tester-passed"]}))

    result = CliRunner().invoke(app, ["release", "status", "--repo", REPO])

    assert result.exit_code == 0, result.output
    assert "v5.26.0" in result.output
    assert "nothing waits" in result.output


def test_status_text_names_each_waiting_pr_its_gate_and_owed_rows(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeClient([_pr(7, "2026-10-03T00:00:00Z")], {7: ["gate:devops"]})
    monkeypatch.setattr(release_cmd, "client_for_target", lambda *a: client)
    monkeypatch.setattr(
        release_cmd, "owed_rows_reader", lambda root: lambda branch: {"ops-post": ("row-x",)}
    )

    result = CliRunner().invoke(app, ["release", "status", "--repo", REPO])

    assert result.exit_code == 0, result.output
    assert "#7" in result.output and "gate:ops-post" in result.output and "row-x" in result.output


def test_a_forge_failure_fails_closed(checkout: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.gh import GhError

    class Boom(FakeClient):
        def list_prs(self, repo: str, state: str, limit: int) -> list[dict[str, Any]]:
            raise GhError("HTTP 502")

    _install(monkeypatch, Boom([], {}))

    result = CliRunner().invoke(app, ["release", "status", "--json", "--repo", REPO])

    assert result.exit_code == 1
    assert "HTTP 502" in result.output


def test_release_is_a_read_only_command() -> None:
    assert "release" in trigger.READ_ONLY_COMMANDS


def test_the_real_owed_rows_reader_reads_no_run_as_no_row(checkout: Path) -> None:
    read = release_cmd.owed_rows_reader(checkout)
    assert read("feat/none") == {}
    assert read("") is None


# -- --from-json: release_forge.py read the forge; fr only decides (credential-free) ----------


def _facts(tmp: Path) -> Path:
    path = tmp / "facts.json"
    path.write_text(
        json.dumps(
            {
                "repo": REPO,
                "last_final": "v5.26.0",
                "since": "2026-10-02T00:00:00+00:00",
                "prs": [
                    {**_pr(7, "2026-10-03T00:00:00Z"), "labels": [{"name": "gate:tester"}]},
                    {**_pr(6, "2026-10-01T00:00:00Z"), "labels": ["gate:tester"]},
                    {
                        **_pr(8, "2026-10-04T00:00:00Z"),
                        "labels": ["gate:tester-passed"],
                        "passesVouched": ["gate:tester-passed"],
                    },  # fmt: skip
                ],
            }
        )
    )
    return path


def test_from_json_decides_without_touching_the_forge(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_forge(*a: object) -> Any:
        raise AssertionError("--from-json must never reach a forge")

    monkeypatch.setattr(release_cmd, "client_for_target", no_forge)
    monkeypatch.setattr(release_cmd, "owed_rows_reader", lambda root, ref=None: lambda b: {})

    result = CliRunner().invoke(
        app, ["release", "status", "--from-json", str(_facts(checkout)), "--json"]
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["last_final"] == "v5.26.0" and data["repo"] == REPO
    assert [w["number"] for w in data["waiting"]] == [7]


def test_an_unreadable_facts_file_fails_closed(checkout: Path) -> None:
    bad = checkout / "bad.json"
    bad.write_text("{not json")
    result = CliRunner().invoke(app, ["release", "status", "--from-json", str(bad), "--json"])
    assert result.exit_code == 2


def test_both_paths_share_one_decision_function(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []
    real = release_cmd.release_status

    def spy(**kw: Any) -> ReleaseStatus:
        seen.append(type(kw["forge"]).__name__)
        return real(**kw)

    monkeypatch.setattr(release_cmd, "release_status", spy)
    _install(monkeypatch, FakeClient([_pr(7, "2026-10-03T00:00:00Z")], {7: ["gate:tester"]}))
    monkeypatch.setattr(release_cmd, "owed_rows_reader", lambda root, ref=None: lambda b: {})

    live = CliRunner().invoke(app, ["release", "status", "--json", "--repo", REPO])
    facts = CliRunner().invoke(
        app, ["release", "status", "--from-json", str(_facts(checkout)), "--json"]
    )

    assert live.exit_code == 0 and facts.exit_code == 0
    assert seen == ["ClientReleaseForge", "FactsReleaseForge"]
    assert json.loads(live.stdout)["waiting"] == json.loads(facts.stdout)["waiting"]


def test_p7_r7_a_read_at_its_limit_warns_and_an_unfetched_tag_is_said(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeClient([_pr(7, "2026-10-03T00:00:00Z")], {7: ["gate:tester"]})
    _install(monkeypatch, client)

    result = CliRunner().invoke(app, ["release", "status", "--repo", REPO, "--limit", "1"])

    assert result.exit_code == 0, result.output
    assert "--limit" in result.output and "may be missing" in result.output
    # The fixture has no origin: the fetch fails and the command says what it assumes.
    assert "assuming this checkout's tags are current" in result.output


@pytest.mark.parametrize("refreshed", ["2099-01-01T00:00:00+00:00", "unreadable"])
def test_from_json_ignores_retired_hold_but_still_checks_gates(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, refreshed: str
) -> None:
    monkeypatch.setattr(release_cmd, "owed_rows_reader", lambda root, ref=None: lambda b: {})
    monkeypatch.setattr(release_cmd, "_final_envs", lambda root: ({"prod": False}, None))
    facts = _facts(checkout)
    doc = json.loads(facts.read_text())
    doc["hold"] = {"state": "open", "scope": "s-9", "wave": 2, "refreshed": refreshed}
    doc["prs"] += [
        {**_pr(10, "2026-10-04T00:00:00Z"), "labels": ["gate:tester@prod"]},
        {**_pr(11, "2026-10-04T00:00:00Z"), "labels": ["gate:ops-pre", "gate:ops-pre-passed"]},
        {
            **_pr(12, "2026-10-04T00:00:00Z"),
            "labels": ["gate:ops-pre", "gate:ops-pre-passed"],
            "opsPrePass": "verified",
        },
    ]
    facts.write_text(json.dumps(doc))

    result = CliRunner().invoke(app, ["release", "status", "--from-json", str(facts), "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert "held" not in data and "hold_unknown" not in data and not data["warnings"]
    assert [(w["number"], w["final"]) for w in data["waiting"]] == [
        (7, ["tester"]),
        (11, ["ops-pre"]),
    ]
    assert [w["number"] for w in data["closeout_only"]] == [10]

    text = CliRunner().invoke(app, ["release", "status", "--from-json", str(facts)])
    assert text.exit_code == 0, text.output
    assert "s-9" not in text.output and "warning:" not in text.output
    assert "2 PR(s) wait: a release now is an RC" in text.output


def test_the_forge_path_reads_no_hold_even_one_left_on_origin(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An old open hold still on origin cannot veto a release."""
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    _git(checkout, "remote", "add", "origin", str(origin))
    stamp = "2099-01-01T00:00:00Z"
    _git(checkout, "commit", "-q", "--allow-empty", "-m",
         f"fr-hold: open scope s-5 wave 2 opened {stamp} refreshed {stamp}")  # fmt: skip
    _git(checkout, "push", "-q", "origin", "HEAD:refs/heads/fr-hold/queue")
    _git(checkout, "reset", "-q", "--hard", "HEAD~1")
    monkeypatch.setattr(release_cmd, "client_for_target", lambda *a: FakeClient([], {}))
    monkeypatch.setattr(release_cmd, "owed_rows_reader", lambda root: lambda branch: {})
    result = CliRunner().invoke(app, ["release", "status", "--json", "--repo", REPO])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout[result.stdout.index("{") :])
    assert "held" not in data and "hold_unknown" not in data
    text = CliRunner().invoke(app, ["release", "status", "--repo", REPO])
    assert "hold could not be read" not in text.output


def test_under_quiet_the_owed_rows_reader_reads_the_fr_branch(
    quiet: Product,
) -> None:
    """A gated, unwalked row of a quiet feature is on `origin/fr`, never on the default
    branch: the reader finds it there (spec 2026-12-03-metadata-off-product-branch R4)."""
    checkout = quiet_feature(quiet)

    read = release_cmd.owed_rows_reader(checkout.path, "origin/main")

    assert read("feat/a") == {"tester": ("r-live",)}
    assert read("feat/none") == {}


def test_an_unreadable_fr_branch_reads_unknown(quiet: Product) -> None:
    """`None`, which `release_status` already treats as an unknown gate state, never `{}`
    (no row owed). The view's refusal is a `TriageError` the reader maps (R3)."""
    checkout = quiet_feature(quiet)
    subprocess.run(
        ["git", "update-ref", "-d", "refs/remotes/origin/fr"], cwd=checkout.path, check=True
    )

    assert release_cmd.owed_rows_reader(checkout.path, "origin/main")("feat/a") is None


__all__ = ["_home", "quiet"]


def test_a_pr_merged_before_its_ops_pre_passed_holds_a_final() -> None:
    """Spec 2026-12-09-gates-and-queue R29a: like an unscoped instance, and said."""
    forge = FakeForge(
        [_pr(8, "2026-10-03T00:00:00Z"), _pr(9, "2026-10-03T01:00:00Z")],
        {8: ["gate:ops-pre"], 9: ["gate:ops-pre", "gate:ops-pre-passed"]},
    )
    forge.ops_pre_verified = lambda n: n == 9  # type: ignore[attr-defined]
    status = release_status(
        repo=REPO, last_final="v1.0.0", since=None, forge=forge, owed_rows=lambda b: {}
    )
    assert [w.number for w in status.waiting] == [8]
    assert status.waiting[0].gates == ("ops-pre",)


def test_an_unverified_ops_pre_pass_label_holds_a_final() -> None:
    """Review p3-r4 (R29c): a bare `gate:ops-pre-passed`, with no verified marker and adder,
    is no pass: the final waits on it, and so does a forge that cannot verify."""
    forge = FakeForge(
        [_pr(9, "2026-10-03T01:00:00Z")], {9: ["gate:ops-pre", "gate:ops-pre-passed"]}
    )
    status = release_status(
        repo=REPO, last_final="v1.0.0", since=None, forge=forge, owed_rows=lambda b: {}
    )
    assert [w.number for w in status.waiting] == [9] and status.waiting[0].gates == ("ops-pre",)
    forge.ops_pre_verified = lambda n: False  # type: ignore[attr-defined]
    status = release_status(
        repo=REPO, last_final="v1.0.0", since=None, forge=forge, owed_rows=lambda b: {}
    )
    assert [w.number for w in status.waiting] == [9]


def test_the_facts_forge_counts_only_a_pass_release_py_verified() -> None:
    from fr.commands.release_cmd import FactsReleaseForge

    labels = [{"name": "gate:ops-pre"}, {"name": "gate:ops-pre-passed"}]
    verified = {"labels": labels, "opsPrePass": "verified"}
    prs = [{**_pr(9, "2026-10-03T01:00:00Z"), "labels": labels},
           {**_pr(10, "2026-10-03T02:00:00Z"), **verified}]  # fmt: skip
    status = release_status(repo=REPO, last_final="v1.0.0", since=None,
                            forge=FactsReleaseForge(prs), owed_rows=lambda b: {})  # fmt: skip
    assert [w.number for w in status.waiting] == [9]


def test_the_facts_forge_counts_only_a_post_merge_pass_release_py_vouched_for() -> None:
    """Review t8-a2: `gate:tester-passed` counts only when `release_forge.py` found its newest add
    by a write-access, non-bot account (`passesVouched`); without it the gate waits."""
    from fr.commands.release_cmd import FactsReleaseForge

    labels = [{"name": "gate:tester"}, {"name": "gate:tester-passed"}]
    prs = [{**_pr(9, "2026-10-03T01:00:00Z"), "labels": labels},
           {**_pr(10, "2026-10-03T02:00:00Z"), "labels": labels,
            "passesVouched": ["gate:tester-passed"]}]  # fmt: skip
    status = release_status(repo=REPO, last_final="v1.0.0", since=None,
                            forge=FactsReleaseForge(prs), owed_rows=lambda b: {})  # fmt: skip
    assert [w.number for w in status.waiting] == [9]
    assert status.waiting[0].gates == ("tester",)


def test_a_live_forge_with_a_hand_swapped_pass_leaves_the_gate_waiting(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R8: `fr release status` holds a PR whose hold label a session swapped for the pass."""
    client = FakeClient([_pr(7, "2026-10-03T00:00:00Z")], {7: ["gate:tester-passed"]})
    client.swapped = frozenset({7})
    _install(monkeypatch, client)
    result = CliRunner().invoke(app, ["release", "status", "--repo", REPO, "--json"])
    assert result.exit_code == 0, result.output
    assert [(w["number"], w["gates"]) for w in json.loads(result.stdout)["waiting"]] == [
        (7, ["tester"])
    ]


def test_a_live_forge_whose_label_adder_is_no_writer_leaves_the_gate_waiting(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeClient(
        [_pr(7, "2026-10-03T00:00:00Z")], {7: ["gate:tester", "gate:tester-passed"]}
    )
    client.repo_permission = lambda repo, login: "triage"  # type: ignore[method-assign]
    _install(monkeypatch, client)
    result = CliRunner().invoke(app, ["release", "status", "--repo", REPO, "--json"])
    assert result.exit_code == 0, result.output
    assert [w["number"] for w in json.loads(result.stdout)["waiting"]] == [7]


def test_the_text_names_a_pr_merged_before_its_pre_merge_gate_passed(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = FakeClient([_pr(7, "2026-10-03T00:00:00Z")], {7: ["gate:ops-pre"]})
    monkeypatch.setattr(release_cmd, "client_for_target", lambda *a: client)
    monkeypatch.setattr(release_cmd, "owed_rows_reader", lambda root: lambda branch: {})

    result = CliRunner().invoke(app, ["release", "status", "--repo", REPO])

    assert result.exit_code == 0, result.output
    assert "#7" in result.output and "gate:ops-pre" in result.output
    assert "merged before its pre-merge gate passed" in result.output


def test_the_client_forge_verifies_an_ops_pre_pass_by_its_adder_and_marker() -> None:
    """Review p3-r4: `fr release status` against the forge applies R29c's reader; with no
    marker the pass is held, and a reader that cannot answer is unknown (l-errors-r1)."""
    from fr.commands.release_cmd import ClientReleaseForge
    from fr.triage.ops_pre_pass import OpsPreUnreadError

    from tests.unit.fakes import TrustAnswers

    class Client(FakeClient, TrustAnswers):
        comments: list[dict[str, Any]] = []  # noqa: RUF012

        def pr_view(self, repo: str, number: int) -> dict[str, Any]:
            return {**super().pr_view(repo, number), "head_oid": "a"}

        def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
            return self.comments

    labels = {9: ["gate:ops-pre", "gate:ops-pre-passed"]}
    client = Client([_pr(9, "2026-10-03T01:00:00Z")], labels)
    forge = ClientReleaseForge(client, REPO, 100)  # type: ignore[arg-type]
    assert not forge.ops_pre_verified(9)  # no marker
    client.comments = [{"body": "<!-- fr:gate-pass ops-pre head=a patch-id=b -->",
                        "author": "operator", "association": "OWNER"}]  # fmt: skip
    assert forge.ops_pre_verified(9)
    status = release_status(
        repo=REPO, last_final="v1.0.0", since=None, forge=forge, owed_rows=lambda b: {}
    )
    assert status.waiting == ()

    class Headless(FakeClient):
        def pr_view(self, repo: str, number: int) -> dict[str, Any]:
            return {"state": "MERGED", "labels": self._labels[number]}

    with pytest.raises(OpsPreUnreadError):  # no head and no label events read: unknown
        ClientReleaseForge(Headless([], labels), REPO, 100).ops_pre_verified(9)  # type: ignore[arg-type]


# -- environments that hold a final (spec 2026-12-09-gates-and-queue R36a, R36b) --------


def _env_forge() -> FakeForge:
    return FakeForge(
        [_pr(2, "2026-10-03T00:00:00Z"), _pr(3, "2026-10-03T01:00:00Z")],
        {2: ["gate:tester@prod"], 3: ["gate:tester@staging", "gate:ops-post@prod"]},
    )


def _env_status(envs: dict[str, bool] | None) -> ReleaseStatus:
    return release_status(repo=REPO, last_final="v5.26.0", since="2026-10-02T00:00:00+00:00",
                          forge=_env_forge(), owed_rows=lambda b: {}, final_envs=envs,
                          envs_missing=None if envs is not None else "lists none")  # fmt: skip


def test_an_instance_at_an_environment_that_holds_no_final_holds_the_close_out_only() -> None:
    status = _env_status({"staging": True, "prod": False})
    assert [w.number for w in status.waiting] == [3]  # #2 holds no final: a final may be cut
    assert status.waiting[0].final == ("tester@staging",)
    assert [w.number for w in status.closeout_only] == [2]
    assert status.warnings == ()


def test_with_no_environment_list_every_instance_holds_a_final_and_it_says_so() -> None:
    status = _env_status(None)
    assert [w.number for w in status.waiting] == [2, 3]
    assert status.waiting[1].final == ("ops-post@prod", "tester@staging")
    assert any("environments" in w and "every gate instance holds a final" in w
               for w in status.warnings)  # fmt: skip


def test_an_unscoped_instance_always_holds_a_final() -> None:
    forge = FakeForge([_pr(2, "2026-10-03T00:00:00Z")], {2: ["gate:tester"]})
    status = release_status(repo=REPO, last_final=None, since=None, forge=forge,
                            owed_rows=lambda b: {}, final_envs={"prod": False})  # fmt: skip
    assert status.waiting[0].final == ("tester",) and status.warnings == ()


def test_the_json_names_each_instance_as_holding_the_final_or_not() -> None:
    data = _env_status({"staging": True, "prod": False}).to_json()
    assert [w["number"] for w in data["waiting"]] == [3]  # release_forge.py reads only `waiting`
    assert data["waiting"][0]["final"] == ["tester@staging"]
    assert [w["number"] for w in data["closeout_only"]] == [2]


def test_the_text_says_which_instance_holds_the_final(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (checkout / ".fr").mkdir()
    (checkout / ".fr" / "settings.yaml").write_text(
        "schema: 4\nenvironments:\n  staging: {holds_final: true}\n  prod: {holds_final: false}\n"
    )
    _git(checkout, "add", "-A")
    _git(checkout, "commit", "-qm", "settings")  # the default branch's settings are read
    client = FakeClient([_pr(7, "2026-10-03T00:00:00Z")],
                        {7: ["gate:tester@staging", "gate:ops-post@prod"]})  # fmt: skip
    _install(monkeypatch, client)
    result = CliRunner().invoke(app, ["release", "status", "--repo", REPO])
    assert result.exit_code == 0, result.output
    assert "gate:tester@staging (holds the final)" in result.output
    assert "gate:ops-post@prod (holds the close-out only)" in result.output


def test_with_no_environment_list_release_status_says_so_even_when_nothing_waits(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R36b: until the list exists every instance holds a final, which release status says
    whenever the repo has none (the checkout has no .fr/settings.yaml)."""
    _install(monkeypatch, FakeClient([_pr(7, "2026-10-03T00:00:00Z")], {7: ["gate:tester-passed"]}))
    result = CliRunner().invoke(app, ["release", "status", "--json", "--repo", REPO])
    assert result.exit_code == 0, result.output
    warnings = json.loads(result.stdout)["warnings"]
    assert any("environments" in w and "lists none" in w for w in warnings)


def test_an_ops_pre_pass_the_forge_cannot_verify_makes_the_gate_state_unknown() -> None:
    """Lens l-errors-r1: a failed read is no "not verified": it raises with its text."""
    from fr.release_status import GateStateUnknownError

    forge = FakeForge(
        [_pr(9, "2026-10-03T01:00:00Z")], {9: ["gate:ops-pre", "gate:ops-pre-passed"]}
    )

    def broken(number: int) -> bool:
        raise RuntimeError("comments: HTTP 502")

    forge.ops_pre_verified = broken  # type: ignore[attr-defined]
    with pytest.raises(GateStateUnknownError, match="#9.*HTTP 502"):
        release_status(
            repo=REPO, last_final="v1.0.0", since=None, forge=forge, owed_rows=lambda b: {}
        )


def test_the_client_forge_binds_the_pass_to_the_merged_head() -> None:
    """Lens l-security-r2: a marker at head A, a diff-changing push B, merged at B: no pass."""
    from fr.commands.release_cmd import ClientReleaseForge

    from tests.unit.fakes import TrustAnswers

    a, b = "a" * 40, "b" * 40

    class Client(FakeClient, TrustAnswers):
        def pr_view(self, repo: str, number: int) -> dict[str, Any]:
            return {**super().pr_view(repo, number), "head_oid": b}

        def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
            return [{"body": f"<!-- fr:gate-pass ops-pre head={a} patch-id=c -->",
                     "author": "operator", "association": "OWNER"}]  # fmt: skip

    client = Client([_pr(9, "2026-10-03T01:00:00Z")],
                    {9: ["gate:ops-pre", "gate:ops-pre-passed"]})  # fmt: skip
    assert not ClientReleaseForge(client, REPO, 100, follows=lambda x, y: False).ops_pre_verified(9)  # type: ignore[arg-type]
    assert ClientReleaseForge(client, REPO, 100, follows=lambda x, y: True).ops_pre_verified(9)  # type: ignore[arg-type]
