"""`fr gate pass` — R14's explicit route (spec 2026-10-14-exit-gates §D).

It swaps a PR's `gate:<g>` for `gate:<g>-passed` and comments what passed it, through
the forge adapter, only with `--yes`; it refuses an unknown gate, a gate that holds no
merge (not post-merge), and a PR that does not carry `gate:<g>`; and it prints the
release dispatch, so a final follows the last pass (R20). The forge is faked.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts import trigger
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.commands import gate_cmd
from fr.verification.labels import gate_pass_comment
from typer.testing import CliRunner

from tests.unit.config_paths import profiles_file
from tests.unit.fakes import FakeGhClient, FakeGhError
from tests.unit.settings_repo import feature_id_of

REPO = "derio-net/super-fr"


def _fake(labels: list[str], state: str = "MERGED") -> FakeGhClient:
    fake = FakeGhClient()
    fake.prs[(REPO, 5)] = {
        "state": state, "draft": False, "head_ref": "feat/x", "base_ref": "main",
        "mergeable": "UNKNOWN", "title": "t", "body": "b", "labels": list(labels),
    }  # fmt: skip
    return fake


@pytest.fixture
def forge(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """A fake forge, run from an empty checkout of its own. The verbs under test read the
    journals and plans of the checkout they run in: from the working directory they used to
    read THIS repository's (770 journals, parsed again for every key: 41 s for one test,
    spec 2026-11-19-local-suite-cost R3), which is also a test touching the repo under test."""
    import subprocess

    checkout = tmp_path / "checkout"
    checkout.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(checkout)], check=True)
    monkeypatch.chdir(checkout)
    holder: dict[str, Any] = {"urls": []}

    def client(repo: str, host: str, root: Path | None) -> FakeGhClient:
        holder["urls"].append(f"https://{host}/{repo}")
        return holder["fake"]

    def install(labels: list[str], state: str = "MERGED") -> FakeGhClient:
        holder["fake"] = _fake(labels, state)
        holder["fake"].urls = holder["urls"]
        monkeypatch.setattr(gate_cmd, "client_for_target", client)
        monkeypatch.setattr("fr._hosts.origin_slug", lambda root: None)
        return holder["fake"]

    return install


@pytest.fixture
def keep_forge(forge: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """`forge`, with this checkout's origin naming the PR's repo: a checkout `--keep` accepts."""

    def install(labels: list[str]) -> FakeGhClient:
        fake = forge(labels)
        monkeypatch.setattr("fr.archive_followups.owed_identity", lambda *a, **k: (REPO, ""))
        return fake

    return install


def _pass(*args: str) -> Any:
    return CliRunner().invoke(
        app, ["gate", "pass", "--repo", REPO, "--pr", "5", "--notes", "walked live", *args]
    )


def _writes(fake: FakeGhClient) -> list[str]:
    return [c[0] for c in fake.calls if c[0] in ("edit_pr_labels", "comment_pr", "ensure_labels")]


def test_without_yes_it_prints_the_swap_and_the_comment_and_writes_nothing(forge: Any) -> None:
    fake = forge(["gate:tester", "verification:live"])

    result = _pass("--gate", "tester")

    assert result.exit_code == 0, result.output
    assert "gate:tester -> gate:tester-passed" in result.output
    assert "walked live" in result.output
    assert "re-run with --yes" in result.output
    assert _writes(fake) == []


def test_with_yes_it_swaps_the_label_and_comments(forge: Any) -> None:
    fake = forge(["gate:tester"])

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    (edit,) = [c[1] for c in fake.calls if c[0] == "edit_pr_labels"]
    assert (edit["add"], edit["remove"]) == (
        frozenset({"gate:tester-passed"}),
        frozenset({"gate:tester"}),
    )
    (comment,) = [c[1] for c in fake.calls if c[0] == "comment_pr"]
    assert comment["pr"] == 5 and "tester" in comment["body"] and "walked live" in comment["body"]
    assert "this was the PR's last gate" in result.output
    assert "gh workflow run" not in result.output


@pytest.mark.parametrize(
    ("gate", "labels", "why"),
    [
        ("qa", ["gate:tester"], "unknown gate"),
        ("owner", ["gate:owner"], "not a post-merge gate"),
        ("ops-post", ["gate:tester"], "does not carry gate:ops-post"),
    ],
)
def test_it_refuses_what_is_not_a_held_post_merge_gate(
    forge: Any, gate: str, labels: list[str], why: str
) -> None:
    fake = forge(labels)

    result = _pass("--gate", gate, "--yes")

    assert result.exit_code == 2, result.output
    assert why in result.output
    assert _writes(fake) == []


def test_the_gate_option_takes_an_instance(forge: Any) -> None:
    """tester-gate-walker R6: `--gate <gate>@<env>`; a pre-merge base keeps today's refusal."""
    fake = forge(["gate:tester@staging"])
    monkey = pytest.MonkeyPatch()
    monkey.setattr(gate_cmd, "_run_envs", lambda state, scoped: ("staging",))
    try:
        result = _pass("--gate", "tester@staging")
    finally:
        monkey.undo()
    assert result.exit_code == 0, result.output
    assert "gate:tester@staging -> gate:tester@staging-passed" in result.output
    refused = _pass("--gate", "owner@x", "--yes")
    assert refused.exit_code == 2, refused.output
    assert "not a post-merge gate" in refused.output
    malformed = _pass("--gate", "tester@Prod", "--yes")
    assert malformed.exit_code == 2 and "is not a gate instance" in malformed.output
    assert _writes(fake) == []


def test_gate_is_a_read_only_command() -> None:
    assert "gate" in trigger.READ_ONLY_COMMANDS


# ------------------------------------------------------------ review p4-r4..r9


def test_p4_r5_it_refuses_a_pr_that_is_not_merged(forge: Any) -> None:
    fake = forge(["gate:tester"], state="OPEN")

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 2, result.output
    assert "is OPEN, not merged" in result.output
    assert _writes(fake) == []


def test_p4_r9_no_release_command_while_another_gate_still_holds(forge: Any) -> None:
    forge(["gate:tester", "gate:ops-post"])

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert "gh workflow run" not in result.output
    assert "gate:ops-post still holds" in result.output


def test_p4_r6_the_host_is_the_named_one_or_the_checkouts_origin(
    forge: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = forge(["gate:tester"])
    assert _pass("--gate", "tester", "--host", "ghe.example.com").exit_code == 0
    assert fake.urls[-1] == f"https://ghe.example.com/{REPO}"

    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: REPO)
    monkeypatch.setattr("fr._hosts.origin_hostname", lambda root: "git.example.org")
    assert _pass("--gate", "tester").exit_code == 0
    assert fake.urls[-1] == f"https://git.example.org/{REPO}"


def test_p4_r4_pass_gate_comments_first_and_never_twice() -> None:
    from fr.verification.labels import gate_pass_comment, pass_gate

    fake = _fake(["gate:tester"])
    pass_gate(fake, REPO, 5, "tester", why="walked")
    order = [c[0] for c in fake.calls if c[0] in ("comment_pr", "edit_pr_labels")]
    assert order == ["comment_pr", "edit_pr_labels"]

    again = _fake(["gate:tester"])
    again.issue_comments[(REPO, 5)] = [
        {"author": again.comment_author, "body": gate_pass_comment("tester", "walked")}
    ]
    pass_gate(again, REPO, 5, "tester", why="walked")
    assert [c[0] for c in again.calls if c[0] == "comment_pr"] == []
    assert [c[0] for c in again.calls if c[0] == "edit_pr_labels"] == ["edit_pr_labels"]

    failing = _fake(["gate:tester"])
    failing.fail_on_mutation = 0  # the comment
    with pytest.raises(Exception, match="configured failure"):
        pass_gate(failing, REPO, 5, "tester", why="walked")
    assert [c[0] for c in failing.calls if c[0] == "edit_pr_labels"] == []


# --- `fr gate backfill` (spec 2026-11-01-gate-backfill) -----------------------------------

BACKFILL_REPO = "example-org/widgets"
FORGE_READS = frozenset({
    "list_issues", "pr_view", "list_prs_by_head", "prs_for_commit", "list_linked_prs",
    "viewer_login", "authenticated_login", "view_issue", "file_exists", "list_dir", "read_file",
    "open_pr_in_repo", "open_pr_for_head", "list_open_issues_with_body", "list_issue_comments",
    "base_rules", "required_check_names", "commit_checks", "label_exists", "pr_required_checks",
    "closing_ref", "repo_merge_methods", "repo_visibility",
})  # fmt: skip


def _only_reads(fake: FakeGhClient) -> list[str]:
    """Every recorded forge call that is not a known READ (an allowlist: a new write verb the
    dry run grew would show up here, a denylist would miss it)."""
    return [c[0] for c in fake.calls if c[0] not in FORGE_READS]


def _backfill_repo(tmp_path: Path) -> Path:
    import subprocess

    root = tmp_path / "widgets"
    root.mkdir()
    for args in (
        ["init", "-q", "-b", "main"],
        ["remote", "add", "origin", f"https://github.com/{BACKFILL_REPO}.git"],
    ):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    from tests.unit.acceptance_helpers import write_fragments

    write_fragments(root, [], repo=BACKFILL_REPO, feature="legacy")
    return root


@pytest.fixture
def backfill_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    root = _backfill_repo(tmp_path)
    fake = FakeGhClient()
    monkeypatch.setattr(gate_cmd, "client_for_target", lambda *a: fake)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.chdir(root)
    return root, fake


def test_backfill_is_a_gate_verb_and_dry_run_writes_nothing(backfill_env: Any) -> None:
    _root, fake = backfill_env

    helped = CliRunner().invoke(app, ["gate", "backfill", "--help"])
    assert helped.exit_code == 0, helped.output
    for flag in ("--yes", "--plan", "--from"):
        assert flag in helped.output

    result = CliRunner().invoke(app, ["gate", "backfill"])

    assert result.exit_code == 0, result.output
    assert _only_reads(fake) == []


def test_the_dry_run_writes_the_plan_file_keeps_edited_decisions_and_never_the_forge(
    backfill_env: Any, tmp_path: Path
) -> None:
    import yaml

    from tests.unit.gatebackfill_fixtures import commit_at, row, write_matrix

    root, fake = backfill_env
    write_matrix(root, [row("r1", "walk-owed")])
    commit_at(root, "seed", "2026-10-30T00:00:00+00:00")
    plan = tmp_path / "home" / ".cache/fr/gate-backfill/example-org--widgets/plan.yaml"

    first = CliRunner().invoke(app, ["gate", "backfill"])

    assert first.exit_code == 0, first.output
    assert "row:r1" in first.output and "gate=tester" in first.output
    data = yaml.safe_load(plan.read_text())
    assert data["repo"] == BACKFILL_REPO
    [entry] = data["entries"]
    assert (entry["key"], entry["decision"]) == ("row:r1", "owed")

    entry["decision"] = "park"
    plan.write_text(yaml.safe_dump(data))
    again = CliRunner().invoke(app, ["gate", "backfill"])

    assert again.exit_code == 0, again.output
    assert yaml.safe_load(plan.read_text())["entries"][0]["decision"] == "park"
    assert "Parked (1)" in again.output
    assert _only_reads(fake) == []


@pytest.mark.parametrize("gate", ["tester", "ops-post"])
def test_gh1322_the_dry_run_says_a_passed_gate_is_tracked_only_and_never_re_gated(
    backfill_env: Any, tmp_path: Path, gate: str
) -> None:
    import yaml

    root, fake = backfill_env
    fake.add_pr(BACKFILL_REPO, 41, state="MERGED", labels=[f"gate:{gate}-passed"])
    fake.issue_comments[(BACKFILL_REPO, 41)] = [  # fr passed it (R7)
        {"author": fake.trust_adder, "body": gate_pass_comment(gate, "walked")}
    ]  # fmt: skip
    fake.add_pr(BACKFILL_REPO, 42, state="MERGED", labels=[])
    manifest = tmp_path / "m.yaml"
    manifest.write_text(yaml.safe_dump({"schema": 1, "items": [
        {"key": "row:done-gate", "kind": "walk", "title": "a", "pr": 41, "gate": gate},
        {"key": "row:held-gate", "kind": "walk", "title": "b", "pr": 42, "gate": gate},
    ]}))  # fmt: skip
    plan = tmp_path / "home" / ".cache/fr/gate-backfill/example-org--widgets/plan.yaml"

    result = CliRunner().invoke(app, ["gate", "backfill", "--from", str(manifest)])

    assert result.exit_code == 0, result.output
    [done] = [ln for ln in result.output.splitlines() if "row:done-gate" in ln]
    [held] = [ln for ln in result.output.splitlines() if "row:held-gate" in ln]
    assert f"gate:{gate} already passed on PR #41: tracked only, never re-gated" in done
    assert "-> owed" in done and "already passed" not in held
    entries = {e["key"]: e for e in yaml.safe_load(plan.read_text())["entries"]}
    assert entries["row:done-gate"]["gate_passed"] is True
    assert entries["row:held-gate"]["gate_passed"] is False
    assert _only_reads(fake) == []
    views = [c[1]["number"] for c in fake.calls if c[0] == "pr_view"]
    # the delivery read is reused: one read of #42; #41's second is the fake's own label-event
    # answer, which it derives from the PR's view while its pass label is counted
    assert views == [41, 41, 42]


@pytest.mark.parametrize("broken", [False, True])
def test_the_backfill_plan_counts_a_pass_label_and_says_when_it_cannot(
    backfill_env: Any, tmp_path: Path, broken: bool
) -> None:
    """R8 (p2a-r8): a pass label with no fr:gate-pass comment is no pass in the plan, and a
    count that cannot be read is said on the entry, never "already passed"."""
    import yaml

    root, fake = backfill_env
    fake.add_pr(BACKFILL_REPO, 41, state="MERGED", labels=["gate:tester-passed"])
    if broken:

        def boom(*a: Any, **k: Any) -> Any:
            raise FakeGhError("HTTP 502")

        fake.list_issue_comments = boom  # type: ignore[method-assign]
    manifest = tmp_path / "m.yaml"
    manifest.write_text(yaml.safe_dump({"schema": 1, "items": [
        {"key": "row:swapped", "kind": "walk", "title": "a", "pr": 41, "gate": "tester"},
    ]}))  # fmt: skip
    plan = tmp_path / "home" / ".cache/fr/gate-backfill/example-org--widgets/plan.yaml"

    result = CliRunner().invoke(app, ["gate", "backfill", "--from", str(manifest)])

    assert result.exit_code == 0, result.output
    [line] = [ln for ln in result.output.splitlines() if "row:swapped" in ln]
    assert "already passed" not in line
    assert ("counts is unknown" in line and "502" in line) is broken
    [entry] = yaml.safe_load(plan.read_text())["entries"]
    assert entry["gate_passed"] is False


@pytest.mark.parametrize(("other", "gate"), [("ops-post", "tester"), ("tester", "ops-post")])
def test_gh1322_the_dry_run_does_not_call_another_gates_pass_this_ones(
    backfill_env: Any, tmp_path: Path, other: str, gate: str
) -> None:
    import yaml

    root, fake = backfill_env
    fake.add_pr(BACKFILL_REPO, 41, state="MERGED", labels=[f"gate:{other}-passed"])
    manifest = tmp_path / "m.yaml"
    manifest.write_text(yaml.safe_dump({"schema": 1, "items": [
        {"key": "row:cross-gate", "kind": "walk", "title": "a", "pr": 41, "gate": gate},
    ]}))  # fmt: skip
    plan = tmp_path / "home" / ".cache/fr/gate-backfill/example-org--widgets/plan.yaml"

    result = CliRunner().invoke(app, ["gate", "backfill", "--from", str(manifest)])

    assert result.exit_code == 0, result.output
    [line] = [ln for ln in result.output.splitlines() if "row:cross-gate" in ln]
    assert "-> owed" in line and "already passed" not in line
    [e] = yaml.safe_load(plan.read_text())["entries"]
    assert e["gate_passed"] is False


def test_backfill_refuses_a_repo_that_disagrees_with_origin_and_yes_before_apply(
    backfill_env: Any,
) -> None:
    bad = CliRunner().invoke(app, ["gate", "backfill", "--repo", "example-org/other"])
    assert bad.exit_code == 2 and "disagrees" in bad.output
    yes = CliRunner().invoke(app, ["gate", "backfill", "--yes"])
    assert yes.exit_code == 2 and "no plan file" in yes.output


def test_p1_r8_an_unwritable_plan_path_is_an_exit_2_refusal_not_a_traceback(
    backfill_env: Any, tmp_path: Path
) -> None:
    blocker = tmp_path / "a-file"
    blocker.write_text("x")

    result = CliRunner().invoke(app, ["gate", "backfill", "--plan", str(blocker / "plan.yaml")])

    assert result.exit_code == 2, result.output
    assert "fr gate backfill:" in result.output
    assert "Traceback" not in result.output and not isinstance(result.exception, OSError)


def _applied_env(backfill_env: Any, tmp_path: Path) -> tuple[Any, FakeGhClient, Path]:
    """A repo whose manifest names an audit gap delivered by merged PR 12; dry-run once."""
    from tests.unit.gatebackfill_fixtures import commit_at, row, write_matrix

    root, fake = backfill_env
    write_matrix(root, [row("r1", "manual")])
    commit_at(root, "seed", "2026-10-30T00:00:00+00:00")
    manifest = tmp_path / "m.yaml"
    manifest.write_text(
        "schema: 1\nitems:\n"
        "  - {key: 'plan:2026-04-02-fleet#p3', kind: audit-gap, title: fleet,"
        " pr: 12, gate: ops-post}\n"
    )
    fake.add_pr(BACKFILL_REPO, 12, state="MERGED", head_ref="feat/r1")
    first = CliRunner().invoke(app, ["gate", "backfill", "--from", str(manifest)])
    assert first.exit_code == 0, first.output
    assert _only_reads(fake) == []
    return root, fake, manifest


def test_yes_applies_the_plan_once_and_a_second_run_writes_nothing(
    backfill_env: Any, tmp_path: Path
) -> None:
    _root, fake, manifest = _applied_env(backfill_env, tmp_path)
    args = ["gate", "backfill", "--from", str(manifest), "--yes"]

    result = CliRunner().invoke(app, args)

    assert result.exit_code == 0, result.output
    assert fake.pr_labels[(BACKFILL_REPO, 12)] == {"gate:ops-post"}
    assert fake.issues[(BACKFILL_REPO, 1)].labels == {"fr:owed"}
    before = fake.attempted_mutations
    again = CliRunner().invoke(app, args)
    assert again.exit_code == 0, again.output
    assert fake.attempted_mutations == before


def test_yes_under_tracking_none_labels_the_pr_only(backfill_env: Any, tmp_path: Path) -> None:
    root, fake, manifest = _applied_env(backfill_env, tmp_path)
    (root / ".devcontainer").mkdir()
    profiles_file(root).write_text("schema_version: 2\ntracking: {type: none}\n")

    result = CliRunner().invoke(app, ["gate", "backfill", "--from", str(manifest), "--yes"])

    assert result.exit_code == 0, result.output
    assert fake.pr_labels[(BACKFILL_REPO, 12)] == {"gate:ops-post"} and not fake.issues


def test_yes_under_forge_labels_off_refuses_before_any_write(
    backfill_env: Any, tmp_path: Path
) -> None:
    """spec 2026-11-04-repo-feature-settings R9: a backfill's one write is the PR's gate
    label, so under `forge.labels: off` it writes nothing and names the setting."""
    import subprocess

    root, fake, manifest = _applied_env(backfill_env, tmp_path)
    (root / ".fr").mkdir()
    (root / ".fr" / "settings.yaml").write_text("forge:\n  labels: 'off'\n")
    for args in (
        ["add", "-A"],
        ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "quiet"],
        ["update-ref", "refs/remotes/origin/main", "HEAD"],  # as a push leaves it
    ):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    before = fake.attempted_mutations
    result = CliRunner().invoke(app, ["gate", "backfill", "--from", str(manifest), "--yes"])

    assert result.exit_code == 2, result.output
    assert "forge.labels: off" in result.output and "nothing was written" in result.output
    assert fake.attempted_mutations == before and not fake.issues


def _comments_policy(root: Path, value: str) -> None:
    import subprocess

    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr" / "settings.yaml").write_text(f"forge:\n  comments: '{value}'\n")
    for args in (
        ["add", "-A"],
        ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", value],
        ["update-ref", "refs/remotes/origin/main", "HEAD"],
    ):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.mark.parametrize("comments", ["on", "off"])
def test_yes_writes_a_comment_only_while_forge_comments_are_on(
    backfill_env: Any, tmp_path: Path, comments: str
) -> None:
    """super-fr#2258: through the command, an adopted issue is commented on under `on`; under
    `off` it is labelled, no comment is written and the report says so."""
    root, fake, manifest = _applied_env(backfill_env, tmp_path)
    fake.add_issue(BACKFILL_REPO, 8, body="by hand")
    plan = tmp_path / "home" / ".cache/fr/gate-backfill/example-org--widgets/plan.yaml"
    doc = yaml.safe_load(plan.read_text())
    (item,) = doc["entries"]
    item["decision"] = f"adopt {BACKFILL_REPO}#8"
    plan.write_text(yaml.safe_dump(doc, sort_keys=False))
    _comments_policy(root, comments)

    result = CliRunner().invoke(app, ["gate", "backfill", "--from", str(manifest), "--yes"])

    assert result.exit_code == 0, result.output
    assert "fr:owed" in fake.issues[(BACKFILL_REPO, 8)].labels
    wrote = [name for name, _ in fake.calls if "comment" in name and not name.startswith("list")]
    assert bool(wrote) is (comments == "on"), fake.calls
    assert ("adopted without a comment (forge.comments: off)" in result.output) is not wrote


def test_yes_refuses_an_unreadable_services_declaration_before_any_write(
    backfill_env: Any, tmp_path: Path
) -> None:
    root, fake, manifest = _applied_env(backfill_env, tmp_path)
    (root / ".devcontainer").mkdir()
    profiles_file(root).write_text(": : not yaml [\n")

    result = CliRunner().invoke(app, ["gate", "backfill", "--from", str(manifest), "--yes"])

    assert result.exit_code == 2 and "services declaration" in result.output
    assert fake.attempted_mutations == 0


def test_a_bare_owed_on_an_open_issue_key_is_refused_at_the_dry_run(
    backfill_env: Any, tmp_path: Path
) -> None:
    """p2-r2: an open `issue:` candidate files no tracker, so `owed` is only valid as `adopt`."""
    import yaml

    _root, fake = backfill_env
    plan = tmp_path / "home" / ".cache/fr/gate-backfill/example-org--widgets/plan.yaml"
    fake.add_issue(BACKFILL_REPO, 8, labels={"fr:owed"}, body="please do it")
    fake.issue_authors[(BACKFILL_REPO, 8)] = "some-stranger"

    assert CliRunner().invoke(app, ["gate", "backfill"]).exit_code == 0
    data = yaml.safe_load(plan.read_text())
    data["entries"][0]["decision"] = "owed"
    plan.write_text(yaml.safe_dump(data))

    result = CliRunner().invoke(app, ["gate", "backfill"])

    assert f"issue:{BACKFILL_REPO}#8" in result.output
    assert result.exit_code == 2, result.output
    assert "adopt it" in result.output and "give the manifest entry an issue:" in result.output


# --- P3.T2: a pass closes the PR's backfill trackers (spec gate-backfill §H, R12) ------------


def _with_tracker(fake: FakeGhClient, n: int = 12, *, pr: int = 5, gate: str = "tester") -> None:
    from fr.gatebackfill import trackers

    fake.comment_author = "fr-bot"
    fake.add_issue(
        REPO, n, labels={"fr:owed"}, body=trackers.tracker_body("row:r-live", "t", gate, pr)
    )


def test_yes_closes_the_prs_trackers_after_the_pass_and_prints_the_discharge(
    keep_forge: Any,
) -> None:
    fake = keep_forge(["gate:tester"])
    _with_tracker(fake)

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    names = [c[0] for c in fake.calls]
    assert names.index("edit_pr_labels") < names.index("close_issue")
    (close,) = [c[1] for c in fake.calls if c[0] == "close_issue"]
    assert close["number"] == 12
    assert close["comment"].startswith("Gate tester passed on #5: walked live; `row:r-live` is")
    assert "closed tracker #12" in result.output


def test_pass_stands_but_parent_tracker_needs_retry_after_last_child(forge: Any) -> None:
    from fr.issue_relations import QualifiedIssue

    fake = forge(["gate:tester"])
    _with_tracker(fake, 1189)
    child = fake.add_issue(REPO, 1191, parent=QualifiedIssue(REPO, 1189))

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 1, result.output
    assert "gate:tester-passed" in fake.pr_labels[(REPO, 5)]
    assert "#1191" in result.output and "to retry the close" in result.output
    assert not [c for c in fake.calls if c[0] in ("comment_issue", "close_issue")]

    child.state = "CLOSED"
    assert fake.issues[(REPO, 1189)].state == "OPEN"
    fake.prs[(REPO, 5)]["labels"] = list(fake.pr_labels[(REPO, 5)])
    fake.calls.clear()
    retry = _pass("--gate", "tester", "--yes")

    assert retry.exit_code == 0, retry.output
    assert _writes(fake) == []
    assert [c[1]["number"] for c in fake.calls if c[0] == "close_issue"] == [1189]


def test_the_dry_run_lists_the_trackers_it_would_close(forge: Any) -> None:
    fake = forge(["gate:tester"])
    _with_tracker(fake)

    result = _pass("--gate", "tester")

    assert "would close tracker #12" in result.output
    assert not [c for c in fake.calls if c[0] == "close_issue"]


def test_a_passed_gate_retries_only_the_close(forge: Any) -> None:
    fake = forge(["gate:tester-passed"])
    _with_tracker(fake)
    fake.comment_pr(REPO, 5, gate_pass_comment("tester", "walked live"))
    fake.calls.clear()

    dry = _pass("--gate", "tester")
    assert dry.exit_code == 0, dry.output
    assert "gate tester already passed on #5; closing its trackers" in dry.output
    assert "would close tracker #12" in dry.output
    assert not [c for c in fake.calls if c[0] == "close_issue"]

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert _writes(fake) == []  # no comment, no label swap
    assert [c[1]["number"] for c in fake.calls if c[0] == "close_issue"] == [12]


def test_a_pr_with_neither_label_still_refuses(forge: Any) -> None:
    forge(["verification:live"])
    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 2
    assert "does not carry gate:tester" in result.output


def test_a_tracker_failure_never_reverses_the_pass_but_exits_1(forge: Any) -> None:
    """gh#1389: the pass stands, but a close that failed is owed work, so the command
    exits 1 (as the already-passed retry and backfill do), never 0."""
    from tests.unit.fakes import FakeGhError

    fake = forge(["gate:tester"])
    _with_tracker(fake)

    def boom(*a: Any, **k: Any) -> Any:
        raise FakeGhError("rate limited")

    fake.list_issues = boom  # type: ignore[method-assign]
    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 1, result.output
    assert "to retry the close" in result.output
    assert "passed: PR #5 now carries gate:tester-passed" in result.output
    assert "rate limited" in result.output


def test_the_retry_hint_is_a_valid_invocation(forge: Any) -> None:
    """p3-r1: the printed `re-run ...` line carries --notes/--repo and parses as a real call."""
    import shlex

    fake = forge(["gate:tester"])
    _with_tracker(fake)

    def boom(*a: Any, **k: Any) -> Any:
        from tests.unit.fakes import FakeGhError

        raise FakeGhError("rate limited")

    fake.list_issues = boom  # type: ignore[method-assign]
    first = _pass("--gate", "tester", "--yes")
    (hint,) = [ln for ln in first.output.splitlines() if "to retry the close" in ln]
    cmd = hint.split("`")[1]
    argv = shlex.split(cmd)
    assert argv[:2] == ["fr", "gate"] and "--notes" in argv and "--repo" in argv
    del fake.list_issues  # the forge recovers
    again = CliRunner().invoke(app, argv[1:])
    assert "Missing option" not in again.output and again.exit_code != 2, again.output


def test_a_hand_swapped_pass_is_a_held_gate_and_passes_so_that_it_counts(forge: Any) -> None:
    """R7, R8 (p2a-r1, p2a-r6): `gate:tester-passed` with no fr:gate-pass comment, added last
    by a login without write access, is a held gate. `fr gate pass` (the walkers' own
    command) passes it: the hold goes back first, so the forge records a new `labeled` event
    by fr's login, and the pass counts."""
    from fr.triage.ops_pre_pass import counted_labels

    fake = forge(["gate:tester-passed"])
    fake.trust_perms = {"guest": "triage"}
    fake.label_log = [{"event": "labeled", "label": "gate:tester-passed", "actor": "guest",
                       "created_at": "2026-11-20T00:00:00Z"}]  # fmt: skip

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert "gate:tester -> gate:tester-passed" in result.output
    edits = [(sorted(c[1]["add"]), sorted(c[1]["remove"])) for c in fake.calls
             if c[0] == "edit_pr_labels"]  # fmt: skip
    assert edits == [(["gate:tester"], []), ([], ["gate:tester-passed"]),
                     (["gate:tester-passed"], ["gate:tester"])]  # fmt: skip
    labels = fake.pr_view(REPO, 5)["labels"]
    assert counted_labels(fake, REPO, 5, labels) == ["gate:tester-passed"]


def _driver(fake: FakeGhClient) -> tuple[Any, Any]:
    """A driver over *fake*, and its own pass of PR 5's tester gate: `(line, acted)`."""
    from types import SimpleNamespace

    from fr.triage.batch_drive_types import Action
    from fr.triage.wave_driver_execute import ExecuteMixin
    from fr.verification.lifecycle import Lifecycle

    driver = SimpleNamespace(
        ledger_off=lambda *a: None, forge_off=lambda *a: "off here", client=lambda *a: fake,
        pr_lifecycle=lambda *a: Lifecycle({}, (), ()), failed_write=False, warned=set(),
        _ledger_rows={},
    )  # fmt: skip
    action = Action("gate-pass", "", "PR #5: every row reads walked", pr=5, gate="tester",
                    repo=REPO)  # fmt: skip
    return driver, lambda: ExecuteMixin._pass_gate(driver, action, SimpleNamespace(), REPO)  # type: ignore[arg-type]


def _driver_pass(fake: FakeGhClient) -> bool:
    """Whether the driver's own pass of PR 5's tester gate reported a pass."""
    driver, run = _driver(fake)
    line, did = run()
    assert did or driver.failed_write, line
    return bool(did)


def test_the_driver_retries_a_pass_whose_count_it_could_not_read(forge: Any) -> None:
    """p2c-r3: like any failed read there: said on every pass, `failed_write` set, no write."""
    fake = forge(["gate:tester-passed"])

    def down(repo: str, number: int) -> Any:
        raise FakeGhError("HTTP 502")

    fake.list_issue_comments = down
    driver, run = _driver(fake)
    for _ in range(2):
        driver.failed_write = False
        line, did = run()
        assert "retried later" in line and "HTTP 502" in line
        assert driver.failed_write and not did
    assert _writes(fake) == []


WRITES = ("ensure_labels", "edit_pr_labels", "comment_pr")


@pytest.mark.parametrize("route", ["command", "driver"])
@pytest.mark.parametrize("applied", [False, True], ids=["refused", "answer lost"])
@pytest.mark.parametrize("nth", range(6))
def test_a_pass_that_fails_at_any_write_is_held_and_a_retry_passes_it_once(
    forge: Any, nth: int, applied: bool, route: str
) -> None:
    """A swapped pass takes six writes: the hold's label, the hold on, the pass off, fr's
    comment, the pass's label, the swap. Each one fails, before it is made or after."""
    from fr.triage.ops_pre_pass import counted_labels

    fake = forge(["gate:tester-passed"])
    fake.trust_perms = {"guest": "triage"}
    fake.label_log = [{"event": "labeled", "label": "gate:tester-passed", "actor": "guest",
                       "created_at": "2026-11-20T00:00:00Z"}]  # fmt: skip
    made: list[str] = []

    def failing(name: str) -> Any:
        real = getattr(fake, name)

        def write(*args: Any, **kw: Any) -> None:
            made.append(name)
            broken = len(made) == nth + 1
            if applied or not broken:
                real(*args, **kw)
            if broken:
                raise FakeGhError("HTTP 502")

        return write

    for name in WRITES:
        setattr(fake, name, failing(name))

    def attempt() -> bool:
        if route == "driver":
            return _driver_pass(fake)
        return _pass("--gate", "tester", "--yes").exit_code == 0

    def counted() -> list[str]:
        return counted_labels(fake, REPO, 5, fake.pr_view(REPO, 5)["labels"])

    assert not attempt() and len(made) == nth + 1
    passed = nth == 5 and applied  # only the last write passes the gate
    assert counted() == ["gate:tester-passed" if passed else "gate:tester"]
    assert attempt()
    assert counted() == ["gate:tester-passed"]
    comments = [c["body"] for c in fake.issue_comments[(REPO, 5)]]
    assert len(comments) == 1 and comments[0].startswith("<!-- fr:gate-pass tester walks=ran -->")


def test_a_gate_pass_comment_by_a_login_without_write_access_does_not_count(forge: Any) -> None:
    """A comment by a triage login is no pass: the gate is held, so the pass runs again."""
    fake = forge(["gate:tester-passed"])
    _with_tracker(fake)
    fake.trust_perms = {"someone-else": "triage"}
    fake.comment_author = "someone-else"
    fake.comment_pr(REPO, 5, gate_pass_comment("tester", "x"))
    fake.comment_author = "fr-bot"

    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 0, result.output
    assert "already passed" not in result.output
    assert "gate:tester -> gate:tester-passed" in result.output


def test_a_pass_another_writer_made_is_accepted(forge: Any) -> None:
    """R7: the retry asks the shared rule, not for the viewer's own comment."""
    fake = forge(["gate:tester-passed"])
    _with_tracker(fake)
    fake.comment_author = "another-maintainer"
    fake.comment_pr(REPO, 5, gate_pass_comment("tester", "x"))

    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 0, result.output
    assert "gate tester already passed on #5" in result.output


def test_a_forge_without_pr_comment_reads_refuses_the_retry(forge: Any) -> None:
    from fr.ghclient import UnsupportedForgeOperation

    fake = forge(["gate:tester-passed"])

    def nope(*a: Any, **k: Any) -> Any:
        raise UnsupportedForgeOperation("glab", "list_issue_comments")

    fake.list_issue_comments = nope  # type: ignore[method-assign]
    result = _pass("--gate", "tester", "--yes")
    out = " ".join(result.output.split())
    assert result.exit_code == 2 and "comments could not be read" in out
    assert "whether tester passed is unknown" in out


# --- R9 (amended): the PR gate ledger, read from the PR's repo (p3-r1, p3-r2, p3-r5) -------

SETTINGS = ".fr/settings.yaml"


def test_p3_r2_with_no_checkout_of_the_repo_the_policy_is_read_through_the_forge(
    forge: Any,
) -> None:
    fake = forge(["gate:tester"])
    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 0, result.output
    assert ("read_file", {"repo": REPO, "path": SETTINGS}) in fake.calls
    assert _writes(fake) == ["comment_pr", "ensure_labels", "edit_pr_labels"]


def test_p3_r5_labels_off_on_the_remote_repo_refuses_before_any_write(forge: Any) -> None:
    fake = forge(["gate:tester"])
    fake.remote_tree[(REPO, SETTINGS)] = "forge:\n  labels: 'off'\n"
    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 2, result.output
    assert "forge.labels: off" in result.output
    assert fake.attempted_mutations == 0


def test_p3_r2_an_unreadable_remote_policy_refuses_before_any_write(forge: Any) -> None:
    from tests.unit.fakes import FakeGhError

    fake = forge(["gate:tester"])

    def broken(repo: str, path: str) -> str:
        raise FakeGhError("HTTP 502: bad gateway")

    fake.read_file = broken  # type: ignore[method-assign]
    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 2, result.output
    assert SETTINGS in result.output and "nothing was written" in result.output
    assert fake.attempted_mutations == 0


def test_p3_r5_comments_off_swaps_the_label_with_no_comment_and_closes_no_tracker(
    forge: Any,
) -> None:
    fake = forge(["gate:tester"])
    _with_tracker(fake)
    fake.remote_tree[(REPO, SETTINGS)] = "forge:\n  comments: 'off'\n"
    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 0, result.output
    assert _writes(fake) == ["ensure_labels", "edit_pr_labels"]  # pass_gate(comment=False)
    assert "comment: none (forge.comments: off)" in result.output
    assert "trackers not closed" in result.output
    assert not [c for c in fake.calls if c[0] == "close_issue"]


def test_p3_r5_comments_off_retries_with_no_fr_gate_pass_comment_check(forge: Any) -> None:
    """Under comments off no pass leaves a comment, so a retry does not ask for one (the
    label alone counts, R7) and closes no tracker (a close carries a comment)."""
    fake = forge(["gate:tester-passed"])
    _with_tracker(fake)
    fake.remote_tree[(REPO, SETTINGS)] = "forge:\n  comments: 'off'\n"
    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 0, result.output
    assert "gate tester already passed on #5" in result.output
    assert not [c for c in fake.calls if c[0] in ("list_issue_comments", "close_issue")]


def test_p3_r1_tracking_none_in_the_checkout_still_writes_the_ledger(
    forge: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """From the repo's own checkout under `tracking: none`: the pass swaps the label and
    comments (the ledger), and closes no tracker (there is none)."""
    from tests.unit.settings_repo import make_repo

    fake = forge(["gate:tester"])
    _with_tracker(fake)
    root = make_repo(tmp_path)
    (root / ".devcontainer").mkdir()
    profiles_file(root).write_text("schema_version: 2\ntracking: {type: none}\n")
    monkeypatch.chdir(root)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda _root: REPO)
    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 0, result.output
    assert _writes(fake) == ["comment_pr", "ensure_labels", "edit_pr_labels"]
    assert not [c for c in fake.calls if c[0] == "read_file"]  # the checkout answered
    assert "trackers not closed: tracking: none" in result.output


# --- gh#1369: an ambiguous delivering PR is resolved by a manifest `pr:` override -------------

AMBIG_PLAN = "2026-10-20-ops"
AMBIG_KEY = f"plan:{AMBIG_PLAN}#p1"


def _ambiguous_env(backfill_env: Any) -> tuple[Path, FakeGhClient]:
    """An open manual phase whose plan two run cursors emitted, on two branches whose PRs
    (21, 22) both merged: the `run` step finds two delivering PRs, an ambiguity."""
    from tests.unit.gatebackfill_fixtures import commit_at, git
    from tests.unit.test_merge_evidence import _write_plan

    root, fake = backfill_env
    _write_plan(root, AMBIG_PLAN, [("manual", False)])
    for rel, branch in (("runs", "feat/ops"), ("implemented/runs", "feat/ops-2")):
        p = root / ARTIFACT_ROOT / rel / "run-ops.yaml"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            f"run: run-ops\nworkflow: fr-goal@1\nbranch: {branch}\n"
            "started: '2026-01-01T09:00:00Z'\ncursor: deliver\nsteps:\n"
            "  plan:\n    state: done\n"
            f"    emitted: {{plan: {ARTIFACT_ROOT}/plans/{AMBIG_PLAN}}}\n"
        )
    commit_at(root, "seed", "2026-10-30T00:00:00+00:00")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")  # published, without a push
    git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    fake.add_pr(BACKFILL_REPO, 21, state="MERGED", head_ref="feat/ops")
    fake.add_pr(BACKFILL_REPO, 22, state="MERGED", head_ref="feat/ops-2")
    return root, fake


def test_gh1369_a_manifest_pr_resolves_an_ambiguous_key_fr_debt_holds(
    backfill_env: Any, tmp_path: Path
) -> None:
    import yaml

    _root, fake = _ambiguous_env(backfill_env)
    # The fixture's commits are pinned in time; a far idle threshold keeps the plan from
    # turning stale as the wall clock passes them (it did on 2026-11-14), which is not
    # what this test is about.
    never_stale = ["--stale-days", "36500"]
    plan = tmp_path / "home" / ".cache/fr/gate-backfill/example-org--widgets/plan.yaml"
    assert CliRunner().invoke(app, ["gate", "backfill", *never_stale]).exit_code == 0
    (before,) = yaml.safe_load(plan.read_text())["entries"]
    assert before["key"] == AMBIG_KEY and before["ambiguous"] == [21, 22]
    assert before["decision"] == "review" and "--from" in before["why"]

    manifest = tmp_path / "m.yaml"
    manifest.write_text(f"schema: 1\nitems:\n  - {{key: '{AMBIG_KEY}', pr: 22}}\n")
    dry = CliRunner().invoke(app, ["gate", "backfill", "--from", str(manifest), *never_stale])
    assert dry.exit_code == 0, dry.output
    (after,) = yaml.safe_load(plan.read_text())["entries"]
    assert after["pr"] == {"number": 22, "basis": "manifest", "planning": False}
    assert after["decision"] == "owed" and after["gate"] == "ops-post" and after["ambiguous"] == []

    result = CliRunner().invoke(
        app, ["gate", "backfill", "--from", str(manifest), "--yes", *never_stale]
    )

    assert result.exit_code == 0, result.output
    assert fake.pr_labels.get((BACKFILL_REPO, 22)) == {"gate:ops-post"}
    assert (BACKFILL_REPO, 21) not in fake.pr_labels
    assert [i.labels for i in fake.issues.values()] == [{"fr:owed"}]


def test_gh1369_an_ambiguous_entry_applied_without_its_manifest_says_how_to_resolve_it(
    backfill_env: Any, tmp_path: Path
) -> None:
    """Hand-editing the plan file's `pr:` is not the route (R15 re-resolves it): the skip says
    which one is."""
    import yaml

    _root, fake = _ambiguous_env(backfill_env)
    plan = tmp_path / "home" / ".cache/fr/gate-backfill/example-org--widgets/plan.yaml"
    assert CliRunner().invoke(app, ["gate", "backfill"]).exit_code == 0
    data = yaml.safe_load(plan.read_text())
    data["entries"][0].update(pr={"number": 22, "basis": "manifest"}, decision="owed")
    plan.write_text(yaml.safe_dump(data))

    result = CliRunner().invoke(app, ["gate", "backfill", "--yes"])

    assert result.exit_code == 0, result.output
    assert "ambiguous (#21, #22)" in result.output and "--from" in result.output
    assert fake.attempted_mutations == 0


# --- fr gate pass --keep (spec 2026-11-08-sweep-fixes R10, R11) --------------------------------

KEEP = "row:r-live"


def _keep_writes(fake: FakeGhClient) -> list[str]:
    writes = {
        "edit_pr_labels", "comment_pr", "ensure_labels", "comment_issue", "edit_issue_body",
        "close_issue",
    }  # fmt: skip
    return [c[0] for c in fake.calls if c[0] in writes]


def test_keep_converts_the_tracker_after_the_pass(keep_forge: Any) -> None:
    from fr.gatebackfill import trackers

    fake = keep_forge(["gate:tester"])
    _with_tracker(fake)

    result = _pass("--gate", "tester", "--keep", KEEP, "--yes")

    assert result.exit_code == 0, result.output
    assert fake.pr_labels[(REPO, 5)] >= {"gate:tester-passed"}
    assert not [c for c in fake.calls if c[0] == "close_issue"]
    assert trackers.fr_passed_marker(fake.issues[(REPO, 12)].body) == ("tester", 5)
    assert "kept #12 open" in result.output


@pytest.mark.parametrize("state", ["OPEN", "UNKNOWN", "CLOSED"])
def test_kept_adopted_issue_only_gets_live_close_guidance_when_eligible(
    keep_forge: Any, state: str
) -> None:
    from fr.gatebackfill import trackers
    from fr.issue_relations import QualifiedIssue

    fake = keep_forge(["gate:tester"])
    key = f"issue:{REPO}#1189"
    fake.add_issue(REPO, 1189, labels={"fr:owed"})
    fake.issue_authors[REPO, 1189] = "someone-else"
    fake.add_issue(REPO, 1191, state=state, parent=QualifiedIssue(REPO, 1189))
    fake.comment_issue(REPO, 1189, trackers.adopt_comment(key, "tester", 5))
    result = _pass("--gate", "tester", "--keep", key, "--yes")
    assert result.exit_code == 0, result.output
    message = fake.issue_comments[REPO, 1189][-1]["body"]
    assert trackers.fr_adopt_passed_marker(message) == (key, "tester", 5)
    assert f"close {REPO}#1189" not in message and f"Refs {REPO}#1189" in message
    assert (f"close {REPO}#1189 by hand" in result.output) == (state == "CLOSED")
    assert (f"Refs {REPO}#1189" in result.output) == (state != "CLOSED")
    assert fake.issues[REPO, 1189].state == "OPEN"


def test_keep_dry_run_writes_nothing(keep_forge: Any) -> None:
    fake = keep_forge(["gate:tester"])
    _with_tracker(fake)
    result = _pass("--gate", "tester", "--keep", KEEP)
    assert result.exit_code == 0, result.output
    assert "would keep #12" in result.output and _keep_writes(fake) == []


def test_keep_of_a_key_no_tracker_holds_is_refused_before_the_pass_writes(keep_forge: Any) -> None:
    fake = keep_forge(["gate:tester"])
    _with_tracker(fake)
    result = _pass("--gate", "tester", "--keep", "row:typo", "--yes")
    assert result.exit_code == 2 and "row:typo" in result.output
    assert _keep_writes(fake) == []
    assert fake.prs[(REPO, 5)]["labels"] == ["gate:tester"]


def test_keep_of_a_key_of_another_pr_or_gate_is_refused(keep_forge: Any) -> None:
    fake = keep_forge(["gate:tester"])
    _with_tracker(fake, pr=6)
    _with_tracker(fake, 13, gate="ops-post")
    result = _pass("--gate", "tester", "--keep", KEEP, "--yes")
    assert result.exit_code == 2 and _keep_writes(fake) == []


def test_keep_is_refused_on_the_retry_route_too(keep_forge: Any) -> None:
    fake = _gate_passed_by_fr(keep_forge)
    _with_tracker(fake)
    before = fake.attempted_mutations
    result = _pass("--gate", "tester", "--keep", "row:typo", "--yes")
    assert result.exit_code == 2 and "row:typo" in result.output
    assert fake.attempted_mutations == before


def _gate_passed_by_fr(install: Any) -> FakeGhClient:
    fake = install(["gate:tester-passed"])
    fake.comment_author = "fr-bot"
    fake.comment_pr(REPO, 5, gate_pass_comment("tester", "walked"))
    return fake


def test_keep_retry_over_an_already_tracked_only_tracker_passes_and_writes_nothing(
    keep_forge: Any,
) -> None:
    fake = _gate_passed_by_fr(keep_forge)
    _with_tracker(fake)
    first = _pass("--gate", "tester", "--keep", KEEP, "--yes")
    assert first.exit_code == 0, first.output
    before = fake.attempted_mutations

    again = _pass("--gate", "tester", "--keep", KEEP, "--yes")

    assert again.exit_code == 0, again.output
    assert fake.attempted_mutations == before


def test_keep_retry_over_an_adopted_issue_already_tracked_only_passes_and_writes_nothing(
    keep_forge: Any, tmp_path: Path
) -> None:
    from fr.gatebackfill import trackers

    fake = _gate_passed_by_fr(keep_forge)
    fake.add_issue(REPO, 9, labels={"fr:owed"}, body="a human's issue")
    fake.issue_authors[(REPO, 9)] = "someone-else"
    fake.comment_issue(
        REPO, 9, trackers.adopt_passed_comment(KEEP, "tester", 5, repo_root=tmp_path)
    )
    before = fake.attempted_mutations
    result = _pass("--gate", "tester", "--keep", KEEP, "--yes")
    assert result.exit_code == 0, result.output
    assert fake.attempted_mutations == before and "gh issue close" not in result.output


def test_the_retry_line_carries_every_keep(keep_forge: Any) -> None:
    import shlex

    fake = keep_forge(["gate:tester"])
    _with_tracker(fake)
    _with_tracker(fake, 13, pr=5)
    fake.issues[(REPO, 13)].body = fake.issues[(REPO, 13)].body.replace("row:r-live", "plan:p#p1")
    from tests.unit.fakes import FakeGhError

    real_edit = fake.edit_issue_body

    def boom(repo: str, number: int, body: str) -> None:
        raise FakeGhError("rate limited")

    fake.edit_issue_body = boom  # type: ignore[method-assign]
    result = _pass("--gate", "tester", "--keep", KEEP, "--keep", "plan:p#p1", "--yes")
    (hint,) = [ln for ln in result.output.splitlines() if "to retry the close" in ln]
    argv = shlex.split(hint.split("`")[1])
    kept = [argv[i + 1] for i, a in enumerate(argv) if a == "--keep"]
    assert kept == [KEEP, "plan:p#p1"]
    # the retry line runs, and finishes the job
    fake.edit_issue_body = real_edit  # type: ignore[method-assign]
    again = CliRunner().invoke(app, argv[1:])
    assert again.exit_code == 0, again.output
    assert not [c for c in fake.calls if c[0] == "close_issue"]


def test_keep_with_no_checkout_is_refused(keep_forge: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = keep_forge(["gate:tester"])
    _with_tracker(fake)
    monkeypatch.setattr(gate_cmd, "_repo_root", lambda: None)
    result = _pass("--gate", "tester", "--keep", KEEP, "--yes")
    assert result.exit_code == 2 and "needs a checkout" in result.output
    assert _keep_writes(fake) == []


def test_p4_r4_a_checkout_of_another_repo_is_no_checkout(
    forge: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R10, R12: its evidence and discharge commands describe some other repo."""
    fake = forge(["gate:tester"])
    _with_tracker(fake)
    monkeypatch.setattr(
        "fr.archive_followups.owed_identity", lambda *a, **k: ("other-org/other", "")
    )

    refused = _pass("--gate", "tester", "--keep", KEEP, "--yes")
    assert refused.exit_code == 2 and f"checkout of {REPO}" in refused.output
    assert _keep_writes(fake) == []

    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 0, result.output
    (close,) = [c[1] for c in fake.calls if c[0] == "close_issue"]
    assert close["comment"] == "Gate tester passed on #5: walked live"
    assert "set-status" not in result.output


def test_p4_r4_the_retry_route_reads_no_other_repos_evidence(
    forge: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _gate_passed_by_fr(forge)
    _with_tracker(fake)
    monkeypatch.setattr(
        "fr.archive_followups.owed_identity", lambda *a, **k: ("other-org/other", "")
    )
    result = _pass("--gate", "tester", "--yes")
    assert result.exit_code == 0, result.output
    (close,) = [c[1] for c in fake.calls if c[0] == "close_issue"]
    assert close["comment"] == "Gate tester passed on #5: walked live"
    refused = _pass("--gate", "tester", "--keep", KEEP, "--yes")
    assert refused.exit_code == 2


def test_p4_r4_the_origin_is_compared_without_case(
    forge: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = forge(["gate:tester"])
    _with_tracker(fake)
    monkeypatch.setattr("fr.archive_followups.owed_identity", lambda *a, **k: (REPO.upper(), ""))
    result = _pass("--gate", "tester", "--keep", KEEP)
    assert result.exit_code == 0, result.output


def test_p4_r11_a_keep_pass_lists_the_trackers_once(keep_forge: Any) -> None:
    fake = keep_forge(["gate:tester"])
    _with_tracker(fake)
    result = _pass("--gate", "tester", "--keep", KEEP, "--yes")
    assert result.exit_code == 0, result.output
    assert len([c for c in fake.calls if c[0] == "list_issues"]) == 1


def test_p4_r4_a_repo_fr_cannot_name_is_no_checkout(
    forge: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = forge(["gate:tester"])
    _with_tracker(fake)
    monkeypatch.setattr("fr.archive_followups.owed_identity", lambda *a, **k: (None, "no origin"))
    assert _pass("--gate", "tester", "--keep", KEEP).exit_code == 2


# --- l-tests-r4: the journal and plan read path, in the fixture's own checkout ---------

_MINIMAL_PLAN = Path(__file__).resolve().parents[1] / "fixtures/plan_folders/valid/minimal"


def _seed_journal_and_plan(checkout: Path) -> None:
    """A complete one-phase plan and a plan journal whose `owed` entry was resolved fixed,
    committed and pushed to a local origin whose HEAD names `main` (R15: evidence is stated
    only from a checkout at the default ref as last fetched, with clean evidence trees)."""
    import shutil
    import subprocess

    from fr.journal.model import JournalEntry, append_journal_entry, journal_path, owed_body

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
            cwd=checkout, check=True, capture_output=True,
        )  # fmt: skip

    plan = checkout / f"{ARTIFACT_ROOT}/plans/corpus-minimal"
    shutil.copytree(_MINIMAL_PLAN, plan)
    phase = plan / "01.yaml"
    phase.write_text(phase.read_text().replace('{ state: " "', '{ state: "x"'))
    path = journal_path(checkout, "plan", "corpus-minimal")
    for entry in (
        JournalEntry(
            kind="owed", scope="plan", id="o1", created="2026-10-11T10:00:00+00:00", title="o",
            body=owed_body(what="w", why="y", how="h", key="row:r-journal"),
        ),
        JournalEntry(
            kind="finding", scope="plan", id="o1-r", created="2026-10-11T10:00:00+00:00",
            title="r", resolves="o1", state="fixed",
        ),
    ):  # fmt: skip
        append_journal_entry(path, "corpus-minimal", entry)
    origin = checkout.parent / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    git("add", "-A")
    git("commit", "-q", "-m", "seed")
    git("remote", "add", "origin", str(origin))
    git("push", "-q", "origin", "main")
    git("fetch", "-q", "origin")
    git("remote", "set-head", "origin", "main")


def test_a_pass_reads_the_checkouts_journal_and_plan_for_the_discharge(keep_forge: Any) -> None:
    """The `forge` fixture's empty checkout keeps the suite off this repo's journals; this is
    the one test that puts a journal and a plan in it, so the read path still runs: a key
    resolved fixed in a plan journal and a plan phase that is complete both read as already
    discharged in the closing comments."""
    from fr.gatebackfill import trackers

    _seed_journal_and_plan(Path.cwd())
    fake = keep_forge(["gate:tester"])
    fake.comment_author = "fr-bot"
    for n, key in ((12, "row:r-journal"), (13, "plan:corpus-minimal#p1")):
        fake.add_issue(
            REPO, n, labels={"fr:owed"}, body=trackers.tracker_body(key, "t", "tester", 5)
        )

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    comments = {c[1]["number"]: c[1]["comment"] for c in fake.calls if c[0] == "close_issue"}
    assert "`row:r-journal` is already discharged: the journal's owed entry" in comments[12]
    assert (
        "`plan:corpus-minimal#p1` is already discharged: plan corpus-minimal phase 1 is complete"
        in comments[13]
    ), comments


# --- spec 2026-12-03 R7: the pass records whether its walks ran ------------------------


@pytest.fixture
def held_row(monkeypatch: pytest.MonkeyPatch) -> None:
    """A run resolves whose tester gate holds one row with no walk and nothing else."""
    from fr.ops import holds

    monkeypatch.setattr(
        gate_cmd,
        "_run_for",
        lambda root, run, head: type("S", (), {"run": "r1", "workflow": "fr-goal@1"}),
    )
    monkeypatch.setattr(gate_cmd, "_run_envs", lambda state, scoped: ())
    monkeypatch.setattr(
        holds,
        "gate_items",
        lambda *a, **k: [holds.GateItem("row r-live (tester)", False, "no walk")],
    )


def test_walks_ran_is_refused_while_a_row_of_the_gate_is_not_walked(
    forge: Any, held_row: None
) -> None:
    fake = forge(["gate:tester"])
    for extra in ((), ("--walks", "ran")):
        result = _pass("--gate", "tester", *extra, "--yes")
        assert result.exit_code == 2, result.output
        assert "row r-live" in result.output
    assert _writes(fake) == []


def test_walks_owed_passes_with_its_tracker_in_the_marker(forge: Any, held_row: None) -> None:
    fake = forge(["gate:tester"])
    result = _pass("--gate", "tester", "--walks", "owed", "--tracker", "derio-net/example#7",
                   "--yes")  # fmt: skip
    assert result.exit_code == 0, result.output
    (comment,) = [c[1] for c in fake.calls if c[0] == "comment_pr"]
    lines = comment["body"].splitlines()
    assert lines[0] == "<!-- fr:gate-pass tester walks=owed tracker=derio-net/example#7 -->"
    assert "walked live" in lines[1]


def test_walks_owed_without_a_tracker_is_refused(forge: Any, held_row: None) -> None:
    fake = forge(["gate:tester"])
    result = _pass("--gate", "tester", "--walks", "owed", "--yes")
    assert result.exit_code == 2 and "--tracker" in result.output
    bad = _pass("--gate", "tester", "--walks", "later", "--yes")
    assert bad.exit_code == 2 and "--walks" in bad.output
    assert _writes(fake) == []


def test_a_retry_reads_the_new_marker_as_fr_s_own_pass(forge: Any) -> None:
    fake = forge(["gate:tester-passed"])
    fake.issue_comments[(REPO, 5)] = [
        {"author": fake.comment_author,
         "body": gate_pass_comment("tester", "n", walks="owed", tracker="derio-net/example#7")}
    ]  # fmt: skip
    result = _pass("--gate", "tester")
    assert result.exit_code == 0, result.output
    assert "already passed" in result.output


def test_under_quiet_the_pass_appends_a_record_to_the_ledger_root(
    forge: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import yaml

    from tests.unit.settings_repo import git, make_repo
    from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "q").mkdir()
    repo = make_repo(tmp_path / "q")
    push_quiet_switch(repo, QUIET)
    git(repo, "checkout", "-q", "-b", "feat/view")
    _start_x(repo)
    monkeypatch.chdir(repo)
    monkeypatch.setattr("fr.archive_followups.owed_identity", lambda *a, **k: (REPO, ""))
    fake = forge(["gate:tester"])
    result = _pass("--gate", "tester", "--walks", "owed", "--tracker", "derio-net/example#7",
                   "--yes")  # fmt: skip
    assert result.exit_code == 0, result.output
    assert [c[0] for c in fake.calls if c[0] == "comment_pr"]
    git(repo, "fetch", "-q", "origin")
    data = yaml.safe_load(git(repo, "show", f"origin/fr:{_passes()}"))
    assert data["schema_version"] == 1  # no skip: a released fr reads it (p3-r6)
    (entry,) = data["passes"]
    assert (entry["gate"], entry["walks"], entry["tracker"], entry["pr"]) == (
        "tester", "owed", "derio-net/example#7", 5,
    )  # fmt: skip
    assert entry["at"]
    # the `after-merge/` directory's record is a registered kind that validation reaches under quiet
    from fr.artifacts.validate import validate_repo

    report = validate_repo(repo)
    assert report.issues == (), [str(i) for i in report.issues]
    assert any(p.name == "gate-passes.yaml" for p in _gate_pass_paths(repo))


def _start_x(repo: Path) -> None:
    """The feature of `feat/x`, whose merge nobody recorded yet, on the `fr` branch."""
    from fr.artifacts.paths import space_for

    from tests.unit.settings_repo import git, plant

    top = space_for(repo).root
    plant(top, "x", "feat/x")
    git(top, "add", "-A", ".")
    git(top, "commit", "-qm", "chore(fr): start x")


def _passes() -> str:
    """Where the passes of `feat/x`, recorded after its merge, are."""
    return f"features/{feature_id_of('x')[:7]}/x/after-merge/gate-passes.yaml"


def _gate_pass_paths(repo: Path) -> list[Path]:
    from fr.artifacts.registry import artifact_kind, iter_paths_of

    return list(iter_paths_of(repo, artifact_kind("gate-pass")))


@pytest.mark.parametrize(
    ("author", "body"),
    [
        ("stranger", "<!-- fr:gate-pass tester -->\nplanted"),  # another author's old marker
        (None, gate_pass_comment("tester", "walked")),  # fr's own, but walks=ran
    ],
    ids=["planted", "other-walks"],
)
def test_p4_r5_only_fr_s_own_identical_marker_stands_for_the_pass(
    author: str | None, body: str
) -> None:
    from fr.verification.labels import pass_gate

    fake = _fake(["gate:tester"])
    fake.issue_comments[(REPO, 5)] = [{"author": author or fake.comment_author, "body": body}]
    pass_gate(fake, REPO, 5, "tester", why="walked", walks="owed",
              tracker="derio-net/example#7")  # fmt: skip
    (posted,) = [c[1]["body"] for c in fake.calls if c[0] == "comment_pr"]
    assert posted.splitlines()[0].endswith("walks=owed tracker=derio-net/example#7 -->")


def test_p4_r9_walks_owed_with_comments_off_and_no_ledger_is_refused(
    forge: Any, held_row: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = forge(["gate:tester"])
    monkeypatch.setattr(gate_cmd, "_forge_policy", lambda repo, client: (False, None))
    result = _pass("--gate", "tester", "--walks", "owed", "--tracker", "derio-net/example#7",
                   "--yes")  # fmt: skip
    assert result.exit_code == 2, result.output
    assert "forge.comments: off" in " ".join(result.output.split())
    assert _writes(fake) == []


def test_p4_r9_under_quiet_with_comments_off_the_ledger_records_owed_before_the_swap(
    forge: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import yaml

    from tests.unit.settings_repo import git, make_repo
    from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "q").mkdir()
    repo = make_repo(tmp_path / "q")
    push_quiet_switch(repo, QUIET)
    git(repo, "checkout", "-q", "-b", "feat/view")
    _start_x(repo)
    monkeypatch.chdir(repo)
    monkeypatch.setattr("fr.archive_followups.owed_identity", lambda *a, **k: (REPO, ""))
    fake = forge(["gate:tester"])
    monkeypatch.setattr(gate_cmd, "_forge_policy", lambda repo, client: (False, None))
    order: list[str] = []
    real = gate_cmd._record_in_ledger

    def record(*a: Any) -> bool:
        order.append("ledger" if not fake.calls or "edit_pr_labels" not in
                     [c[0] for c in fake.calls] else "late")  # fmt: skip
        return real(*a)

    monkeypatch.setattr(gate_cmd, "_record_in_ledger", record)
    result = _pass("--gate", "tester", "--walks", "owed", "--tracker", "derio-net/example#7",
                   "--yes")  # fmt: skip
    assert result.exit_code == 0, result.output
    assert order == ["ledger"], "recorded once, before the label swap"
    git(repo, "fetch", "-q", "origin")
    data = yaml.safe_load(git(repo, "show", f"origin/fr:{_passes()}"))
    assert data["passes"][0]["walks"] == "owed"


# ------------------------------------------------ who releases (gates-and-queue R36, R52)


_TRAIN = "queue:\n  ci: push\n  release: train\n  release_program: [python3, x.py]\n  land: push\n"


def test_under_a_train_the_last_gate_says_the_driver_releases_on_its_next_pass(
    forge: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fetched quiet configuration wins even without a configuration worktree."""
    from fr.config.space import config_space

    from tests.unit.test_config_space import _commit, _push_orphan, quiet_repo

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    root = quiet_repo(tmp_path)
    _commit(root, ".fr/triage.yaml", "queue: {release: workflow}\n", push=False)
    _push_orphan(root, "fr-config", {".fr/triage.yaml": _TRAIN})
    monkeypatch.chdir(root)
    forge(["gate:tester"])
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: REPO)
    monkeypatch.setattr("fr._hosts.origin_hostname", lambda root: "github.com")
    monkeypatch.setattr(gate_cmd, "_forge_policy", lambda repo, client: (True, None))

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert "driver makes the final on its next pass" in result.output
    assert "gh workflow run" not in result.output
    assert not config_space(root).checkout.exists()

    forge(["gate:tester"])
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: REPO)
    other = _pass("--gate", "tester", "--host", "git.example.invalid", "--yes")
    assert other.exit_code == 0, other.output
    assert "queue.release cannot be told" in other.output
    assert "driver makes the final" not in other.output
    assert "gh workflow run" not in other.output


@pytest.mark.parametrize(
    ("text", "want"),
    [
        (_TRAIN, "train"),
        ("queue:\n  release: none\n", "none"),
        ("queue: {release: workflow}\n", None),
        ("queue: {ci: push}\n", "none"),
        ("tiers: []\n", "none"),
        (None, "none"),
        ("queue: [not, a, block]\n", None),
        ("queue: [", None),
    ],
)
def test_the_release_mode_is_read_from_the_repos_triage_config(
    tmp_path: Path, text: str | None, want: str | None
) -> None:
    from tests.unit.settings_repo import make_repo
    from tests.unit.test_config_space import _commit

    root = make_repo(tmp_path)
    if text is not None:
        _commit(root, ".fr/triage.yaml", text)
    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr" / "triage.yaml").write_text("queue: {release: uncommitted}\n")
    got = gate_cmd.queue_release_mode(root)
    if want is None:  # lens l-errors-r6: unread says why, and the line names it
        assert isinstance(got, gate_cmd.ModeUnknown) and got.why
        line = gate_cmd.release_line(got)
        assert got.why in line and "gh workflow run" not in line
        if text is not None and "workflow" in text:
            assert "release: train" in line and "release: none" in line
        return
    assert got == want
    line = gate_cmd.release_line(got)
    assert "gh workflow run" not in line
    assert ("driver makes the final" in line) == (want == "train")
    assert ("does not make releases" in line) == (want == "none")
    assert "cannot be told" not in line


@pytest.mark.parametrize("ci", ["true", "false"])
def test_an_unfetched_origin_cannot_use_local_main_or_ci_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ci: str
) -> None:
    from tests.unit.settings_repo import git
    from tests.unit.test_config_space import _commit

    monkeypatch.setenv("CI", ci)
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "remote", "add", "origin", "https://git.example.invalid/o/r.git")
    _commit(tmp_path, ".fr/triage.yaml", _TRAIN, push=False)
    if ci == "true":
        git(tmp_path, "switch", "-qc", "feat/other")
    mode = gate_cmd.target_release_mode("o/r", tmp_path, "git.example.invalid")
    assert isinstance(mode, gate_cmd.ModeUnknown) and "default ref" in mode.why


@pytest.mark.parametrize("remote", ["upstream", "origin/backup"])
def test_another_default_remote_cannot_supply_release_advice(tmp_path: Path, remote: str) -> None:
    from tests.unit.settings_repo import git, make_repo
    from tests.unit.test_config_space import _commit

    root = make_repo(tmp_path)
    _commit(root, ".fr/triage.yaml", _TRAIN, push=False)
    # Recent Git refuses to add overlapping names but still reads existing config.
    git(root, "config", f"remote.{remote}.url", "https://git.example.invalid/o/other.git")
    git(root, "update-ref", f"refs/remotes/{remote}/main", "HEAD")
    git(root, "config", "checkout.defaultRemote", remote)
    assert isinstance(gate_cmd.queue_release_mode(root), gate_cmd.ModeUnknown)


@pytest.mark.parametrize(
    "text",
    [
        "queue: {ci: push, release: train}",
        _TRAIN.replace("land: push", "land: merge"),
        _TRAIN.replace("  ci: push\n", ""),
        _TRAIN + "version: {source: {file: x, key: v}, files: [x], set: update}\n",
    ],
)
def test_a_refused_train_cannot_promise_a_final(tmp_path: Path, text: str) -> None:
    from tests.unit.settings_repo import make_repo
    from tests.unit.test_config_space import _commit

    root = make_repo(tmp_path)
    _commit(root, ".fr/triage.yaml", text)
    mode = gate_cmd.queue_release_mode(root)
    assert isinstance(mode, gate_cmd.ModeUnknown)
    assert "driver makes the final" not in gate_cmd.release_line(mode)


def test_stealth_release_advice_needs_the_tracking_config_tip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.settings_repo import git
    from tests.unit.test_config_space import _commit, stealth_repo

    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    root, clone = stealth_repo(tmp_path, home)
    unread = gate_cmd.queue_release_mode(root)
    assert isinstance(unread, gate_cmd.ModeUnknown) and "SettingsError" in unread.why

    git(tmp_path, "init", "-q", "-b", "main-config", str(clone))
    git(clone, "remote", "add", "origin", str(tmp_path / "track.git"))
    _commit(clone, "local--work/.fr/triage.yaml", _TRAIN)
    assert gate_cmd.queue_release_mode(root) == "train"


def test_the_release_mode_is_read_only_from_a_checkout_of_the_prs_repo(tmp_path: Path) -> None:
    """Review p10-r8: `--repo` names another repo than the checkout's origin: its setting is
    not read from here, and the line says it could not tell rather than a wrong one."""
    from tests.unit.settings_repo import git, make_repo
    from tests.unit.test_config_space import _commit

    root = make_repo(tmp_path)
    _commit(root, ".fr/triage.yaml", _TRAIN)
    git(root, "remote", "set-url", "origin", "https://git.example.invalid/o/elsewhere.git")
    other = gate_cmd.target_release_mode("o/r", root, "git.example.invalid")
    assert isinstance(other, gate_cmd.ModeUnknown) and "o/elsewhere" in other.why
    assert gate_cmd.target_release_mode("O/Elsewhere", root, "GIT.EXAMPLE.INVALID") == "train"
    none = gate_cmd.target_release_mode("o/r", None, "git.example.invalid")
    assert isinstance(none, gate_cmd.ModeUnknown) and "checkout" in none.why


def test_backfill_refuses_an_unusable_debt_config_without_a_traceback(backfill_env: Any) -> None:
    root, fake = backfill_env
    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr" / "debt.yaml").write_text("bogus: 1\n")

    result = CliRunner().invoke(app, ["gate", "backfill"])

    assert result.exit_code == 2, result.output
    assert "fr gate backfill: .fr/debt.yaml" in result.output
    assert _only_reads(fake) == []


# --- 2026-12-batch-forge-writes R7, R8: the repo's pr_authors at a gate pass ----------------


@pytest.mark.parametrize(("author", "closed"), [("fr-two", [12]), ("someone-else", [])])
def test_a_pass_closes_a_tracker_by_another_pr_authors_login(
    keep_forge: Any, author: str, closed: list[int]
) -> None:
    fake = keep_forge(["gate:tester"])
    _with_tracker(fake)
    fake.issue_authors[(REPO, 12)] = author
    fake.remote_tree[(REPO, ".fr/triage.yaml")] = "pr_authors: [fr-two]\n"

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert [c[1]["number"] for c in fake.calls if c[0] == "close_issue"] == closed


@pytest.mark.parametrize("retry", [False, True])
def test_keep_takes_a_tracker_by_another_pr_authors_login(keep_forge: Any, retry: bool) -> None:
    """R7: the check before the pass knows the second host's tracker too, and so does the one
    of a retry over a gate that passed already."""
    from fr.gatebackfill import trackers

    fake = _gate_passed_by_fr(keep_forge) if retry else keep_forge(["gate:tester"])
    _with_tracker(fake)
    fake.issue_authors[(REPO, 12)] = "fr-two"
    fake.remote_tree[(REPO, ".fr/triage.yaml")] = "pr_authors: [fr-two]\n"

    result = _pass("--gate", "tester", "--keep", KEEP, "--yes")

    assert result.exit_code == 0, result.output
    assert not [c for c in fake.calls if c[0] == "close_issue"]
    assert trackers.fr_passed_marker(fake.issues[(REPO, 12)].body) == ("tester", 5)


@pytest.mark.parametrize("broken", ["pr_authors: {not: a list}\n", None], ids=["invalid", "forge"])
def test_unreadable_pr_authors_at_a_pass_say_so_once_and_trust_only_the_viewer(
    keep_forge: Any, monkeypatch: pytest.MonkeyPatch, broken: str | None
) -> None:
    fake = keep_forge(["gate:tester"])
    _with_tracker(fake)
    _with_tracker(fake, 13)
    fake.issue_authors[(REPO, 13)] = "fr-two"
    if broken is not None:
        fake.remote_tree[(REPO, ".fr/triage.yaml")] = broken
    else:
        real = fake.read_file_at_ref

        def down(repo: str, path: str, ref: str) -> str:
            if path == ".fr/triage.yaml":
                raise FakeGhError("HTTP 502: bad gateway")
            return real(repo, path, ref)

        monkeypatch.setattr(fake, "read_file_at_ref", down)

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert len([ln for ln in result.output.splitlines() if "pr_authors not read" in ln]) == 1
    assert [c[1]["number"] for c in fake.calls if c[0] == "close_issue"] == [12]
