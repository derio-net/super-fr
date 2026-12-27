"""Offline tests of the release checker's forge facts, trust and tag helpers."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT

from tests.unit.gate_pass_table import COMMENTS_OFF, ROWS, Row, marker

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "release_forge.py"
spec = importlib.util.spec_from_file_location("release_forge_script", SCRIPT)
assert spec and spec.loader
release_forge = importlib.util.module_from_spec(spec)
sys.modules["release_forge_script"] = release_forge
spec.loader.exec_module(release_forge)

sys.path.insert(0, str(REPO / "scripts"))

BASE = "4.23.0"
PLAN_META = f"{ARTIFACT_ROOT}/plans/demo/_meta.yaml"
ARCHIVED_META = f"{ARTIFACT_ROOT}/implemented/plans/old/_meta.yaml"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _lock(version: str) -> str:
    return (
        "version = 1\n"
        "\n"
        "[[package]]\n"
        'name = "demo"\n'
        f'version = "{version}"\n'
        'source = { editable = "packages/demo" }\n'
        "\n"
        "[[package]]\n"
        'name = "requests"\n'
        'version = "2.31.0"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
        "\n"
        "[[package]]\n"
        'name = "super-fr-workspace"\n'
        f'version = "{version}"\n'
        'source = { editable = "." }\n'
    )


def _seed(repo: Path, version: str = BASE) -> None:
    files = {
        "pyproject.toml": f'[project]\nname = "super-fr-workspace"\nversion = "{version}"\n',
        "packages/demo/pyproject.toml": f'[project]\nname = "demo"\nversion = "{version}"\n',
        "packages/demo/src/demo/__init__.py": 'FLOOR = ">=4.20.0,<5.0.0"\n',
        "packages/fr-opencode-plugin/package.json": json.dumps(
            {"name": "fr-opencode-plugin", "version": version}, indent=2
        )
        + "\n",
        "packages/fr-harness-core/package.json": json.dumps(
            {"name": "fr-harness-core", "version": version}, indent=2
        )
        + "\n",
        "packages/fr-omp-extension/package.json": json.dumps(
            {"name": "fr-omp-extension", "version": version}, indent=2
        )
        + "\n",
        "plugins/super-fr/.claude-plugin/plugin.json": json.dumps(
            {"name": "super-fr", "version": version}, indent=4
        )
        + "\n",
        ".claude-plugin/marketplace.json": json.dumps(
            {"plugins": [{"name": "super-fr", "version": version}]}, indent=4
        )
        + "\n",
        "uv.lock": _lock(version),
        "README.md": "# demo\n",
        ".changes/README.md": "# fragments\n",
        PLAN_META: "slug: demo\nfr_version: '>=4.20.0,<5.0.0'\nschema_version: 2\n",
        ARCHIVED_META: "slug: old\nfr_version: '>=3.0.0,<4.0.0'\n",
    }
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


WAITS = [{"number": 7, "final": ["tester"]}]


def test_the_default_decide_runs_fr_credential_free_from_the_facts_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        monkeypatch.setenv(var, "secret")
    monkeypatch.setenv("FR_RELEASE_STATUS_TOKEN", "secret")
    facts = tmp_path / "facts.json"
    facts.write_text("{}")
    calls: list[tuple[list[str], object]] = []

    def run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, kw.get("env")))
        doc = {"schema": 1, "repo": "o/r", "last_final": "v1.0.0", "since": None, "waiting": WAITS}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(doc), "")

    assert release_forge._run_release_decide(tmp_path, facts, run=run) == WAITS
    ((cmd, env),) = calls
    assert cmd[-5:] == ["release", "status", "--from-json", str(facts), "--json"]
    assert isinstance(env, dict)
    assert "secret" not in env.values()
    assert "GH_CONFIG_DIR" in env  # an empty gh config: no stored login either


@pytest.mark.parametrize(
    ("rc", "out"),
    [(1, ""), (0, "not json"), (0, json.dumps({"schema": 1})), (0, json.dumps({"schema": 2}))],
)
def test_the_default_decide_fails_closed(tmp_path: Path, rc: int, out: str) -> None:
    def run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, rc, out, "boom")

    with pytest.raises(release_forge.ReleaseError):
        release_forge._run_release_decide(tmp_path, tmp_path / "f.json", run=run)


def test_plain_git_commands_carry_no_forge_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_TOKEN", "secret")
    envs: list[object] = []

    def fake(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        envs.append(kw.get("env"))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(release_forge.subprocess, "run", fake)
    release_forge._git(tmp_path, "tag", "--list")
    release_forge._git(tmp_path, "push", "origin", "refs/tags/v1.0.0", auth=True)
    plain, pushed = envs
    assert isinstance(plain, dict) and "GH_TOKEN" not in plain
    assert pushed is None  # the push alone authenticates, through gh's helper


def test_the_merged_pr_read_uses_the_workflow_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GH_TOKEN", "app-token")
    monkeypatch.setenv("FR_RELEASE_STATUS_TOKEN", "workflow-token")
    envs: list[object] = []

    def fake(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        envs.append(kw.get("env"))
        return subprocess.CompletedProcess(cmd, 0, "[]", "")

    monkeypatch.setattr(release_forge.subprocess, "run", fake)
    release_forge._run_gh_read(["pr", "list"])
    (env,) = envs
    assert isinstance(env, dict) and env["GH_TOKEN"] == "workflow-token"


def test_the_forge_read_counts_only_landed_prs_including_a_closed_landing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # every merged PR's comments are read for typed obligations (§D), which names the repo
    monkeypatch.setenv("GITHUB_REPOSITORY", "derio-net/example")
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "base")
    _git(tmp_path, "tag", "v4.23.0")
    _git(tmp_path, "switch", "-qc", "feature")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "references an unrelated issue (#77)")
    _git(tmp_path, "switch", "-q", "main")
    _git(tmp_path, "merge", "-q", "--no-ff", "-m", "Merge pull request #9", "feature")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "release: vnext documentation (#10)")

    closed = {"state": "CLOSED", "number": 9, "labels": ["gate:tester"]}
    answers = {"list": [], "/commits/": [], "/comments": [[]], "9": closed,
               "10": {"state": "OPEN", "number": 10}}  # fmt: skip
    with pytest.raises(release_forge.GateStateUnknownError, match=r"misses #10 \(state OPEN\)"):
        release_forge.merged_facts(tmp_path, release_forge.Commands(gh_read=_gh_answers(answers)))
    answers["10"] = {"state": "CLOSED", "number": 10, "labels": []}
    _, _, prs = release_forge.merged_facts(
        tmp_path, release_forge.Commands(gh_read=_gh_answers(answers))
    )
    assert [p["number"] for p in prs] == [9, 10]
    # where each landed, and that its date is that commit's (release-fragment-pin R1, p1-r6)
    head = _git(tmp_path, "rev-parse", "HEAD").strip()
    assert [p["landing"] for p in prs] == [_git(tmp_path, "rev-parse", "HEAD^").strip(), head]
    assert all(p["landingDated"] is True for p in prs)
    assert prs[0]["mergedAt"] == _git(tmp_path, "log", "-1", "--format=%cI", "HEAD^").strip()


def _merged(number: int, commit: str, at: str) -> dict[str, object]:
    return {"number": number, "mergedAt": at, "headRefOid": "9" * 40, "labels": [],
            "mergeCommit": {"oid": commit}}  # fmt: skip


def _pulls(*numbers: int, base: str = "main") -> list[dict[str, object]]:
    return [{"number": n, "merged_at": "2026-12-20T00:00:00Z", "base": {"ref": base}}
            for n in numbers]  # fmt: skip


def test_only_a_pr_merged_after_the_last_final_and_in_this_checkout_is_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gh#2217: a train's release commit is dated at its build, before the forge marks its PRs
    merged, so `merged:>=` lists them again and v11.2.1 was refused as 11.3.0."""
    monkeypatch.setenv("GITHUB_REPOSITORY", "derio-net/example")
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "Merge pull request #7 from a")
    shipped = _git(tmp_path, "rev-parse", "HEAD").strip()
    _git(tmp_path, "commit", "--allow-empty", "-qm", "release: v4.23.0")
    _git(tmp_path, "tag", "v4.23.0")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "Merge pull request #8 from b")
    landed = _git(tmp_path, "rev-parse", "HEAD").strip()
    late = "2099-01-01T00:00:00Z"
    answers = {"list": [_merged(7, shipped, late), _merged(8, landed, late),
                        _merged(9, "f" * 40, late)],  # merged after this checkout
               f"/commits/{landed}/pulls": _pulls(8), "/comments": [[]]}  # fmt: skip
    _, _, prs = release_forge.merged_facts(
        tmp_path, release_forge.Commands(gh_read=_gh_answers(answers))
    )
    assert [p["number"] for p in prs] == [8]
    assert prs[0]["landing"] == landed and "landingDated" not in prs[0]  # the forge dated it


@pytest.mark.parametrize("subject, author", [
    ("feat: the number was edited away", "dev"),
    ("release: v4.24.0", "github-actions[bot]"),  # #2088: never dropped by author or subject
    ("fix: follow-up to (#5)", "dev"),
])  # fmt: skip
def test_a_landing_is_the_pr_the_forge_names_for_its_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, subject: str, author: str
) -> None:
    """#2085: a landing whose merged-PR read lags is missed by name, whatever its commit says;
    a PR merged into another branch did not land on main."""
    monkeypatch.setenv("GITHUB_REPOSITORY", "derio-net/example")
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "base")
    _git(tmp_path, "tag", "v4.23.0")
    _git(tmp_path, "-c", f"user.name={author}", "commit", "--allow-empty", "-qm", subject)
    answers = {"list": [], "/pulls": [*_pulls(42), *_pulls(43, base="feat/base")],
               "42": {"state": "MERGED", "number": 42}}  # fmt: skip
    with pytest.raises(release_forge.GateStateUnknownError, match=r"misses #42 \(state MERGED\)"):
        release_forge.merged_facts(tmp_path, release_forge.Commands(gh_read=_gh_answers(answers)))
    answers = {"list": []}  # the forge cannot say whose commit it is
    with pytest.raises(release_forge.GateStateUnknownError, match="no such read"):
        release_forge.merged_facts(tmp_path, release_forge.Commands(gh_read=_gh_answers(answers)))


def test_an_unpassed_typed_ops_pre_waits_whatever_the_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p5-r6: a schema-2 run owing `ops-pre` merged by hand after its label was removed,
    never passed: the merged-PR read names `ops-pre` among the PR's typed waits."""
    from fr.verification.lifecycle import Owed, owed_marker, release_marker

    monkeypatch.setenv("GITHUB_REPOSITORY", "derio-net/example")
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "base")
    merged, digest = "9" * 40, "a" * 64
    pr = {"number": 9, "state": "MERGED", "mergedAt": "2026-12-20T00:00:00Z",
          "headRefOid": merged, "labels": []}  # fmt: skip
    owed = {"body": owed_marker(Owed("r1", digest, True, ())), "user": {"login": "op"}}
    for comments, waits in (
        ([owed], ["ops-pre"]),
        (
            [
                owed,
                {"body": release_marker(merged, "2" * 40, "r1", digest), "user": {"login": "op"}},
            ],
            None,
        ),  # fmt: skip
    ):
        answers = {"list": [pr], "/comments": [comments], "/permission": {"permission": "write"}}
        _, _, prs = release_forge.merged_facts(
            tmp_path, release_forge.Commands(gh_read=_gh_answers(answers))
        )
        assert prs[0].get("lifecycleWaits") == waits


def test_comments_that_cannot_be_read_leave_the_typed_obligations_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """lens-batch-lifecycle-unread-test: a merged PR whose comments the checker cannot read
    carries `lifecycleUnread` (never "nothing owed"), and `fr release status --from-json`
    turns that record into an unknown gate state, which holds the release."""
    from fr.commands.release_cmd import FactsReleaseForge
    from fr.release_status import GateStateUnknownError, release_status

    monkeypatch.setenv("GITHUB_REPOSITORY", "derio-net/example")
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "base")
    pr = {"number": 9, "state": "MERGED", "mergedAt": "2026-12-20T00:00:00Z",
          "headRefOid": "9" * 40, "labels": []}  # fmt: skip
    answers = {"list": [pr], "/permission": {"permission": "write"}}  # no comments answer
    _, _, prs = release_forge.merged_facts(
        tmp_path, release_forge.Commands(gh_read=_gh_answers(answers))
    )
    assert "no such read" in prs[0]["lifecycleUnread"] and "lifecycleWaits" not in prs[0]
    with pytest.raises(GateStateUnknownError, match="#9's typed obligations could not be read"):
        release_status(repo="derio-net/example", last_final="v1.0.0", since=None,
                       forge=FactsReleaseForge(prs), owed_rows=lambda b: {})  # fmt: skip


@pytest.mark.parametrize(
    ("comments", "settings", "counted"),
    [
        ([], None, []),
        ([marker("tester")], None, ["gate:tester-passed"]),
        ([], COMMENTS_OFF, ["gate:tester-passed"]),
        (None, None, None),
    ],
    ids=["swapped-by-hand", "passed-by-fr", "comments-off", "comments-unread"],
)
def test_the_merged_pr_read_counts_a_pass_label_by_the_pass_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, comments: list[str] | None,
    settings: str | None, counted: list[str] | None,
) -> None:  # fmt: skip
    """R7, R8 where the checker joins them: a merged PR that carries only `gate:tester-passed`
    waits unless fr's comment is on it or the repo turns comments off (its settings)."""
    monkeypatch.setenv("GITHUB_REPOSITORY", "derio-net/example")
    repo = _settings_repo(tmp_path, "", settings)
    label = "gate:tester-passed"
    pr = {"number": 9, "title": "t", "url": "", "mergedAt": "2026-12-20T00:00:00Z",
          "headRefName": "feat/x", "headRefOid": "9" * 40, "labels": [{"name": label}]}  # fmt: skip
    events = [{"event": "labeled", "label": {"name": label}, "actor": {"login": "op"}}]
    answers = {"list": [pr], "/events": [events], "/permission": {"permission": "write"}}
    if comments is not None:
        answers["/comments"] = [[{"body": b, "user": {"login": "op"}} for b in comments]]
    cmds = release_forge.Commands(
        gh_read=_gh_answers(answers),
        decide=lambda _, facts: _decided(json.loads(facts.read_text("utf-8"))),
    )
    if counted is None:
        with pytest.raises(release_forge.GateStateUnknownError, match="#9's gate passes.*no such"):
            release_forge.merged_facts(repo, cmds)
        return
    _, _, prs = release_forge.merged_facts(repo, cmds)
    assert prs[0]["passesVouched"] == counted
    waiting = release_forge.waiting_prs(repo, cmds)
    assert [w["number"] for w in waiting] == ([] if counted else [9])


def _decided(facts: Any) -> list[dict[str, object]]:
    """fr's own decision over the checker's facts, in process."""
    from fr.commands.release_cmd import FactsReleaseForge
    from fr.release_status import release_status

    status = release_status(
        repo="derio-net/example",
        last_final=None,
        since=None,
        forge=FactsReleaseForge(facts["prs"]),
        owed_rows=lambda b: {},
    )
    return [{"number": w.number} for w in status.waiting]


def test_a_capped_merged_pull_request_read_is_unknown(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "main")
    prs = [{"number": n} for n in range(release_forge.MERGED_PR_LIMIT)]
    with pytest.raises(release_forge.GateStateUnknownError, match="its limit"):
        release_forge.merged_facts(
            tmp_path, release_forge.Commands(gh_read=_gh_answers({"list": prs}))
        )


def _gh_answers(
    answers: dict[str, object],
) -> Callable[[list[str]], subprocess.CompletedProcess[str]]:
    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        key = next((k for k in answers if any(k in a for a in args)), None)
        if key is None:
            return subprocess.CompletedProcess(args, 1, "", "no such read")
        return subprocess.CompletedProcess(args, 0, json.dumps(answers[key]), "")

    return read


def _ops_pre_pr(head: str = "a") -> dict[str, object]:
    return {"number": 9, "headRefOid": head,
            "labels": [{"name": "gate:ops-pre"}, {"name": "gate:ops-pre-passed"}]}  # fmt: skip


def test_an_ops_pre_pass_is_verified_by_its_adder_and_marker() -> None:
    """Review p3-r4 (R29c): the pass counts only when the label's last adder and a marker
    comment's author are no bot and hold write permission; a bare label is no pass."""
    labeled = [[{"event": "labeled", "label": {"name": "gate:ops-pre-passed"},
                 "actor": {"login": "op"}}]]  # fmt: skip
    marker = [
        [{"body": "<!-- fr:gate-pass ops-pre head=a patch-id=b -->", "user": {"login": "op"}}]
    ]
    ok = {"/events": labeled, "/comments": marker, "/permission": {"permission": "write"}}
    cmds = release_forge.Commands(gh_read=_gh_answers(ok))
    assert release_forge.ops_pre_pass_verified(cmds, "o/r", _ops_pre_pr())
    for broken in (
        {**ok, "/comments": [[]]},  # no marker
        {**ok, "/permission": {"permission": "read"}},  # no write access
    ):
        assert not release_forge.ops_pre_pass_verified(
            release_forge.Commands(gh_read=_gh_answers(broken)), "o/r", _ops_pre_pr()
        )
    for unread in ("/events", "/comments", "/permission"):  # lens l-errors-r1: unknown
        partial = {k: v for k, v in ok.items() if k != unread}
        with pytest.raises(release_forge.GateStateUnknownError, match="no such read"):
            release_forge.ops_pre_pass_verified(
                release_forge.Commands(gh_read=_gh_answers(partial)), "o/r", _ops_pre_pr()
            )
    bot = {**ok, "/events": [[{"event": "labeled", "label": {"name": "gate:ops-pre-passed"},
                               "actor": {"login": "x[bot]"}}]]}  # fmt: skip
    assert not release_forge.ops_pre_pass_verified(
        release_forge.Commands(gh_read=_gh_answers(bot)), "o/r", _ops_pre_pr()
    )


def _succession_repo(tmp_path: Path) -> tuple[Path, str, str, str]:
    """A repo with a head A, an empty commit after it (a clean succession) and a commit that
    changes a file (no clean succession)."""
    repo = tmp_path / "r"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)

    def commit(*args: str) -> str:
        who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(["git", "-C", str(repo), *who, "commit", "-q", *args], check=True)
        return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True,
                              capture_output=True, text=True).stdout.strip()  # fmt: skip

    (repo / "f").write_text("1\n")
    subprocess.run(["git", "-C", str(repo), "add", "f"], check=True)
    a = commit("-m", "a")
    empty = commit("--allow-empty", "-m", "empty")
    (repo / "f").write_text("2\n")
    changed = commit("-am", "changed")
    return repo, a, empty, changed


def test_an_ops_pre_pass_is_bound_to_the_merged_head(tmp_path: Path) -> None:
    """Lens l-security-r2: a marker at head A, a push B that changes the diff, merged at B, is
    no pass; merged at A, or at a head A leads to by a clean succession, is one."""
    repo, a, empty, changed = _succession_repo(tmp_path)
    labeled = [[{"event": "labeled", "label": {"name": "gate:ops-pre-passed"},
                 "actor": {"login": "op"}}]]  # fmt: skip
    marker = [[{"body": f"<!-- fr:gate-pass ops-pre head={a} patch-id=c -->",
                "user": {"login": "op"}}]]  # fmt: skip
    ok = {"/events": labeled, "/comments": marker, "/permission": {"permission": "write"}}
    cmds = release_forge.Commands(gh_read=_gh_answers(ok))
    assert release_forge.ops_pre_pass_verified(cmds, "o/r", _ops_pre_pr(a), repo)
    assert release_forge.ops_pre_pass_verified(cmds, "o/r", _ops_pre_pr(empty), repo)
    assert not release_forge.ops_pre_pass_verified(cmds, "o/r", _ops_pre_pr(changed), repo)
    with pytest.raises(release_forge.GateStateUnknownError, match="merged head"):
        release_forge.ops_pre_pass_verified(cmds, "o/r", _ops_pre_pr(""), repo)


def test_a_repo_slug_that_cannot_be_read_makes_the_gate_state_unknown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Lens l-errors-r1: with a pass label to verify and no OWNER/NAME, nothing is verified,
    and that is unknown, never a held PR."""
    pr = {**_ops_pre_pr(), "title": "t", "url": "u", "mergedAt": "2026-12-01T00:00:00Z"}
    monkeypatch.setattr(release_forge, "last_final", lambda repo: None)
    monkeypatch.setattr(release_forge, "_repo_slug", lambda cmds: "")
    cmds = release_forge.Commands(gh_read=lambda args: subprocess.CompletedProcess(
        args, 0, json.dumps([pr]), ""))  # fmt: skip
    with pytest.raises(release_forge.GateStateUnknownError, match="OWNER/NAME"):
        release_forge.merged_facts(tmp_path, cmds)


def _landed_pr(tmp_path: Path, bring_in: str) -> tuple[Path, str, str]:
    """A PR at head A (its pass), then a clean merge of *bring_in* (`main` as it then stood, or
    the author's own `side` branch), then landed on main by a merge commit, `origin/main`
    published. Returns the repo, A and the merged head."""
    repo, base, _empty, _changed = _succession_repo(tmp_path)

    def git(*args: str) -> str:
        who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        return subprocess.run(["git", "-C", str(repo), *who, *args], check=True,
                              capture_output=True, text=True).stdout.strip()  # fmt: skip

    git("checkout", "-q", "-b", "feat", base)
    (repo / "g").write_text("the PR's change\n")
    git("add", "g")
    git("commit", "-q", "-m", "feat")
    a = git("rev-parse", "HEAD")
    git("checkout", "-q", "-b", "side", base)
    (repo / "evil").write_text("unreviewed\n")
    git("add", "evil")
    git("commit", "-q", "-m", "side")
    git("checkout", "-q", "feat")
    git("merge", "-q", "--no-edit", bring_in)
    merged = git("rev-parse", "HEAD")
    git("checkout", "-q", "main")
    git("merge", "-q", "--no-ff", "--no-edit", "feat")
    git("update-ref", "refs/remotes/origin/main", "main")
    return repo, a, merged


def test_an_ops_pre_pass_survives_a_merge_of_main_only(tmp_path: Path) -> None:
    """Lens l-security-r2: after the PR merged, a clean merge of the author's own side branch
    after the pass is no pass, though the side branch is reachable from main through the PR's
    landing; a clean merge of main as it stood before the landing keeps it; with no
    `origin/main` to judge the merge by, it is unknown."""
    labeled = [[{"event": "labeled", "label": {"name": "gate:ops-pre-passed"},
                 "actor": {"login": "op"}}]]  # fmt: skip

    def cmds_for(a: str) -> Any:
        marker = [[{"body": f"<!-- fr:gate-pass ops-pre head={a} patch-id=c -->",
                    "user": {"login": "op"}}]]  # fmt: skip
        ok = {"/events": labeled, "/comments": marker, "/permission": {"permission": "write"}}
        return release_forge.Commands(gh_read=_gh_answers(ok))

    repo, a, merged = _landed_pr(tmp_path / "main", "main")
    assert release_forge.ops_pre_pass_verified(cmds_for(a), "o/r", _ops_pre_pr(merged), repo)
    repo, a, merged = _landed_pr(tmp_path / "side", "side")
    assert not release_forge.ops_pre_pass_verified(cmds_for(a), "o/r", _ops_pre_pr(merged), repo)
    subprocess.run(["git", "-C", str(repo), "update-ref", "-d", "refs/remotes/origin/main"],
                   check=True)  # fmt: skip
    with pytest.raises(release_forge.GateStateUnknownError, match="origin/main"):
        release_forge.ops_pre_pass_verified(cmds_for(a), "o/r", _ops_pre_pr(merged), repo)


def _post_pass_pr() -> dict[str, object]:
    names = ("gate:tester", "gate:tester-passed", "gate:ops-post@prod", "gate:ops-post@prod-passed")
    return {"number": 9, "headRefOid": "a", "labels": [{"name": n} for n in names]}


def test_a_post_merge_pass_is_vouched_for_only_by_a_writer() -> None:
    """Review t8-a2 (R36b): `gate:<g>-passed` on a merged PR counts only when the newest add
    of that label is by a write-access, non-bot account; `release_forge.py` records which, for
    `fr release status --from-json` to read. A failed read is unknown. Under `forge.comments:
    off` that is the whole rule; the comment is the shared table's."""
    events = [[{"event": "labeled", "label": {"name": "gate:tester-passed"},
                "actor": {"login": "op"}},
               {"event": "labeled", "label": {"name": "gate:ops-post@prod-passed"},
                "actor": {"login": "triager"}}]]  # fmt: skip

    def perms(login: str) -> dict[str, str]:
        return {"permission": {"op": "write", "triager": "triage"}[login]}

    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        url = next(a for a in args if a.startswith("repos/"))
        if url.endswith("/events"):
            return subprocess.CompletedProcess(args, 0, json.dumps(events), "")
        login = url.split("/collaborators/")[1].removesuffix("/permission")
        return subprocess.CompletedProcess(args, 0, json.dumps(perms(login)), "")

    cmds = release_forge.Commands(gh_read=read)
    assert release_forge.gate_passes_vouched(cmds, "o/r", _post_pass_pr(), comments_off=True) == [
        "gate:tester-passed"
    ]
    removed = [[*events[0], {"event": "unlabeled", "label": {"name": "gate:tester-passed"},
                             "actor": {"login": "op"}}]]  # fmt: skip
    answers = {"/events": removed, "/permission": {"permission": "write"}}
    gone = release_forge.Commands(gh_read=_gh_answers(answers))
    assert release_forge.gate_passes_vouched(gone, "o/r", _post_pass_pr(), comments_off=True) == [
        "gate:ops-post@prod-passed"
    ]
    with pytest.raises(release_forge.GateStateUnknownError, match="no such read"):
        release_forge.gate_passes_vouched(
            release_forge.Commands(gh_read=_gh_answers({})), "o/r", _post_pass_pr()
        )
    assert release_forge.gate_passes_vouched(release_forge.Commands(gh_read=_gh_answers({})), "o/r",
                                       _ops_pre_pr()) == []  # fmt: skip


# -- where fr stood for each merged PR (spec 2026-12-batch-release-fragment-pin R2a, R5) -----


def _activity(
    pages: list[list[dict[str, object]]],
) -> tuple[list[list[str]], Callable[[list[str]], subprocess.CompletedProcess[str]]]:
    """A forge whose `fr` activity log is *pages*, each linked to the next by its cursor."""
    calls: list[list[str]] = []

    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        route = args[-1]
        index = int(route.rsplit("after=c", 1)[1]) if "after=c" in route else 0
        link = (f'link: <https://api.github.com/x?after=c{index + 1}>; rel="next"\r\n'
                if index + 1 < len(pages) else "")  # fmt: skip
        out = f"HTTP/2.0 200 OK\r\n{link}\r\n{json.dumps(pages[index])}"
        return subprocess.CompletedProcess(args, 0, out, "")

    return calls, read


def _move(at: str, kind: str = "push") -> dict[str, object]:
    return {"timestamp": at, "activity_type": kind, "before": "a" * 40, "after": "b" * 40}


def test_the_fr_pages_are_read_by_cursor_back_past_the_oldest_merge() -> None:
    from datetime import UTC, datetime

    pages = [[_move("2026-12-20T12:00:00Z")], [_move("2026-12-20T11:00:00Z")],
             [_move("2026-12-20T10:00:00Z")], [_move("2026-12-20T09:00:00Z")]]  # fmt: skip
    calls, read = _activity(pages)
    oldest = datetime(2026, 12, 20, 11, 0, tzinfo=UTC)  # a move in its second is after it
    got = release_forge.fr_pages(release_forge.Commands(gh_read=read), "o/r", oldest)
    assert [p["entries"] for p in got] == pages[:3]
    assert [p["next"] for p in got] == ["c1", "c2", "c3"]
    assert calls[0][:2] == ["api", "-i"] and "activity?ref=refs/heads/fr" in calls[0][-1]
    assert calls[1][-1].endswith("&after=c1")


def test_the_fr_pages_stop_at_the_creation_and_at_the_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime

    long_ago = datetime(2020, 1, 1, tzinfo=UTC)
    created = [[_move("2026-12-20T12:00:00Z")], [_move("2026-12-20T11:00:00Z", "branch_creation")],
               [_move("2026-12-20T10:00:00Z")]]  # fmt: skip
    _, read = _activity(created)
    got = release_forge.fr_pages(release_forge.Commands(gh_read=read), "o/r", long_ago)
    assert len(got) == 2
    monkeypatch.setattr(release_forge, "FR_PAGE_CAP", 3)
    calls, read = _activity([[_move(f"2026-12-2{9 - n}T00:00:00Z")] for n in range(6)])
    got = release_forge.fr_pages(release_forge.Commands(gh_read=read), "o/r", long_ago)
    assert len(got) == len(calls) == 3


def test_the_pages_are_as_many_and_as_long_as_frs() -> None:
    """Else the check reaches less far back than the driver (l-tests-r7)."""
    from fr.ghclient import RELEASE_PAGE_CAP
    from fr.real_ghclient import RealGhClient
    from fr.real_ghrestclient import RealGhRestClient

    assert release_forge.FR_PAGE_CAP == RELEASE_PAGE_CAP
    calls, read = _activity([[]])
    release_forge.fr_pages(release_forge.Commands(gh_read=read), "o/r", None)
    assert calls[0][-1].endswith("&per_page=100")
    assert RealGhClient.PER_PAGE == RealGhRestClient.PER_PAGE == 100


def test_a_failed_page_read_is_a_release_error() -> None:
    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 1, "", "HTTP 502")

    with pytest.raises(release_forge.ReleaseError, match="HTTP 502"):
        release_forge.fr_pages(release_forge.Commands(gh_read=read), "o/r", None)


def test_a_page_with_no_body_is_a_release_error_never_the_logs_end() -> None:
    """Lens l-errors-r1."""

    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, "HTTP/2.0 200 OK\r\nX: y\r\n\r\n", "")

    with pytest.raises(release_forge.ReleaseError, match="page of fr's push log"):
        release_forge.fr_pages(release_forge.Commands(gh_read=read), "o/r", None)


def test_the_placed_prs_come_from_fr_with_the_pages_and_the_earlier_prs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    earlier = [{"number": 1, "headRefName": "feat/a", "isCrossRepository": False,
                "mergedAt": "2026-12-20T09:30:00Z"}]  # fmt: skip
    pages = [[_move("2026-12-20T12:00:00Z")], [_move("2026-12-20T10:00:00Z")],
             [_move("2026-12-20T09:00:00Z")], [_move("2026-12-20T08:00:00Z")]]  # fmt: skip
    _, activity = _activity(pages)

    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        if args[0] == "api":
            return activity(args)
        assert args[:2] == ["pr", "list"] and "feat/a" in args
        return subprocess.CompletedProcess(args, 0, json.dumps(earlier), "")

    seen: list[dict[str, object]] = []

    def place(repo: Path, path: Path) -> list[dict[str, object]]:
        doc = json.loads(path.read_text())
        seen.append(doc)
        return [{**p, "frCommit": "c" * 40} for p in doc["prs"]]

    pr = {"number": 2, "headRefName": "feat/a", "isCrossRepository": False,
          "mergedAt": "2026-12-20T11:30:00Z"}  # fmt: skip
    cmds = release_forge.Commands(gh_read=read, place=place)
    got = release_forge.placed_prs(tmp_path, cmds, [pr], "f" * 40)
    assert got == [{**pr, "frCommit": "c" * 40}]
    (doc,) = seen
    assert doc["schema"] == 1 and doc["fr_commit"] == "f" * 40
    assert doc["earlier"] == {"feat/a": earlier}
    # back past the previous merge from the same head, not only past the PR's own
    assert len(doc["pages"]) == 3


def test_the_fragments_command_runs_credential_free_and_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_TOKEN", "secret")
    calls: list[tuple[list[str], object]] = []
    answers = iter([
        (0, json.dumps({"schema": 1, "prs": [{"number": 1, "frCommit": None}]})),
        (1, ""), (0, "not json"), (0, json.dumps({"schema": 2, "prs": []})),
    ])  # fmt: skip

    def run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, kw.get("env")))
        rc, out = next(answers)
        return subprocess.CompletedProcess(cmd, rc, out, "PR #1: the log is cut")

    path = tmp_path / "f.json"
    assert release_forge._run_release_fragments(tmp_path, path, run=run) == [
        {"number": 1, "frCommit": None}
    ]
    cmd, env = calls[0]
    assert cmd[-4:] == ["release", "fragments", "--from-json", str(path)]
    assert isinstance(env, dict) and "secret" not in env.values() and "GH_CONFIG_DIR" in env
    with pytest.raises(release_forge.ReleaseError, match="PR #1: the log is cut"):
        release_forge._run_release_fragments(tmp_path, path, run=run)
    for _ in range(2):
        with pytest.raises(release_forge.ReleaseError):
            release_forge._run_release_fragments(tmp_path, path, run=run)


def _table_reads(row: Row) -> Callable[[list[str]], subprocess.CompletedProcess[str]]:
    """The checker's forge for one PR of the shared table (`gate_pass_table.ROWS`)."""
    listed = row.events or [("labeled", n, a, "2026-12-01T00:00:00Z")
                            for n, a in row.adders.items()]  # fmt: skip
    events = [[{"event": e, "label": {"name": n}, "actor": {"login": a}, "created_at": at}
               for e, n, a, at in listed]]  # fmt: skip
    comments = [[{"body": body, "user": {"login": f"{a}[bot]" if a in row.apps else a}}
                 for a, body in row.comments]]  # fmt: skip

    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        url = next(a for a in args if a.startswith("repos/"))
        if url.endswith("/events"):
            got: object = events
        elif url.endswith("/comments"):
            got = comments
        else:
            login = url.split("/collaborators/")[1].removesuffix("/permission")
            if (failed := row.perms.get(login, "")).startswith("gh: "):
                return subprocess.CompletedProcess(args, 1, "", failed)
            got = {"permission": row.perms.get(login, "read")}
        return subprocess.CompletedProcess(args, 0, json.dumps(got), "")

    return read


@pytest.mark.parametrize("name", sorted(ROWS))
def test_the_checker_counts_a_pass_as_fr_does(name: str) -> None:
    """R7: `release_forge.py` cannot import fr, so the shared table holds it to
    `fr.triage.ops_pre_pass.vouched_passes`' answers (`test_ops_pre_pass.py`)."""
    row = ROWS[name]
    pr = {"number": 9, "headRefOid": "a", "labels": [{"name": n} for n in row.labels]}
    cmds = release_forge.Commands(gh_read=_table_reads(row))
    if row.counted is None:
        with pytest.raises(release_forge.GateStateUnknownError, match="rate limit"):
            release_forge.gate_passes_vouched(cmds, "o/r", pr, comments_off=row.comments_off)
        return
    got = release_forge.gate_passes_vouched(cmds, "o/r", pr, comments_off=row.comments_off)
    assert tuple(got) == row.counted


def test_an_unread_comment_list_leaves_the_pass_unknown() -> None:
    labeled = [[{"event": "labeled", "label": {"name": "gate:tester-passed"},
                 "actor": {"login": "op"}}]]  # fmt: skip
    answers = {"/events": labeled, "/permission": {"permission": "write"}}
    pr = {"number": 9, "labels": [{"name": "gate:tester-passed"}]}
    with pytest.raises(release_forge.GateStateUnknownError, match="no such read"):
        release_forge.gate_passes_vouched(
            release_forge.Commands(gh_read=_gh_answers(answers)), "o/r", pr
        )


def _settings_repo(tmp_path: Path, config: str | None, local: str | None) -> Path:
    """A checkout with *local* as its `.fr/settings.yaml` and, unless *config* is None, an
    `origin/fr-config` whose `.fr/settings.yaml` is *config* ("" for a branch without it)."""
    repo = tmp_path / "r"
    (repo / ".fr").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    if local is not None:
        (repo / ".fr/settings.yaml").write_text(local)
    (repo / "README.md").write_text("x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "main")
    if config is not None:
        _git(repo, "checkout", "-q", "--orphan", "fr-config")
        _git(repo, "rm", "-rqf", ".")
        (repo / ".fr").mkdir(exist_ok=True)
        (repo / ".fr/keep").write_text("")
        if config:
            (repo / ".fr/settings.yaml").write_text(config)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", "config")
        _git(repo, "update-ref", "refs/remotes/origin/fr-config", "HEAD")
        _git(repo, "checkout", "-q", "main")
    return repo


QUIET_ON = "placement: quiet\n"
QUIET_OFF = "placement: quiet\nforge:\n  comments: off\n"


@pytest.mark.parametrize(
    ("config", "local", "off"),
    [
        (QUIET_OFF, None, True),  # quiet: the switch's own setting
        (QUIET_ON, COMMENTS_OFF, False),  # quiet: the checkout's is not read
        ("", COMMENTS_OFF, True),  # no switch: the checkout's
        ("placement: repo\n", None, False),  # the default is on
        ("", "forge:\n  comments: 'on'\n", False),
    ],
)
def test_the_checker_reads_forge_comments_from_the_reviewed_settings(
    tmp_path: Path, config: str, local: str | None, off: bool
) -> None:
    repo = _settings_repo(tmp_path, config, local)
    assert release_forge.forge_comments_off(repo) is off


@pytest.mark.parametrize(
    ("config", "local", "why"),
    [
        (None, COMMENTS_OFF, "origin/fr-config cannot be read"),
        ("placement: quiet\nforge:\n  comments: maybe\n", None, "neither on nor off"),
        ("", "forge: [\n", "not valid YAML"),
    ],
)
def test_settings_the_checker_cannot_read_leave_the_passes_unknown(
    tmp_path: Path, config: str | None, local: str, why: str
) -> None:
    repo = _settings_repo(tmp_path, config, local)
    with pytest.raises(release_forge.GateStateUnknownError, match=why):
        release_forge.forge_comments_off(repo)


def test_the_checker_reads_the_comments_it_is_given_and_none_itself() -> None:
    """p2b-r6: `merged_facts` reads each PR's comments once and hands them to the pass rule."""
    row = ROWS["label and comment"]
    reads = _table_reads(row)
    asked: list[str] = []

    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        asked.extend(a for a in args if a.startswith("repos/"))
        return reads(args)

    pr = {"number": 9, "labels": [{"name": "gate:tester-passed"}]}
    comments = [{"body": b, "user": {"login": a}} for a, b in row.comments]
    got = release_forge.gate_passes_vouched(
        release_forge.Commands(gh_read=read), "o/r", pr, comments=comments
    )
    assert got == ["gate:tester-passed"]
    assert not [a for a in asked if a.endswith("/comments")]


def test_the_check_step_runs_with_what_the_checker_imports() -> None:
    """p2b-r1: the workflow's check step runs outside the project's environment, so it names
    every package the checker imports; the step's own command imports them all."""
    import shutil

    workflow = yaml.safe_load((REPO / ".github/workflows/release.yml").read_text())
    steps = [s for job in workflow["jobs"].values() for s in job.get("steps", [])]
    (run,) = [s["run"] for s in steps if "release_check.py check" in str(s.get("run"))]
    assert "--with pyyaml==6.0.3" in run
    if shutil.which("uv") is None:
        pytest.skip("uv is not installed")
    probe = ("import sys; sys.path.insert(0, 'scripts'); import yaml, tomllib, json, tempfile, "
             "changes, release_program, release_forge, release_check")  # fmt: skip
    argv = run.replace("scripts/release_check.py check", "").split() + ["-c", probe]
    env = {k: v for k, v in __import__("os").environ.items() if k != "VIRTUAL_ENV"}
    done = subprocess.run(argv, cwd=REPO, capture_output=True, text=True, env=env, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
