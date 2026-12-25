"""The probe trust grant (spec 2026-11-29-tester-gate-walker R21): the ops fingerprint over
the probe set, the files it names and the committed code tree, in its own store."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.ops import trust as ops_trust
from fr.tester import trust
from fr.tester.probes_model import Probe

PROBES = [Probe(id="check", run="./scripts/check.sh --quick")]


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True)
    (root / "scripts/check.sh").write_text("echo ok\n")
    (root / "app.py").write_text("print(1)\n")
    for args in (
        ["init", "-q"],
        ["config", "user.email", "t@example.org"],
        ["config", "user.name", "t"],
        ["add", "-A"],
        ["commit", "-qm", "init"],
    ):
        _git(root, *args)
    monkeypatch.setenv("FR_TESTER_TRUST_DIR", str(tmp_path / "tester-trust"))
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "ops-trust"))
    return root


class Asker:
    def __init__(self, *answers: bool) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []
        self.said: list[str] = []

    def confirm(self, text: str) -> bool:
        self.asked.append(text)
        return self.answers.pop(0) if self.answers else True

    def say(self, line: str) -> None:
        self.said.append(line)


def _ensure(repo: Path, asker: Asker, probes: list[Probe] = PROBES) -> bool:
    return trust.ensure_grant(repo, repo, "plan-x", probes, say=asker.say, confirm=asker.confirm)


def test_no_probe_runs_before_a_grant(repo: Path) -> None:
    asker = Asker(False)
    assert _ensure(repo, asker) is False
    assert trust.load_grant(repo, "plan-x") is None
    assert asker.asked and any("run: ./scripts/check.sh --quick" in s for s in asker.said)
    assert any("scripts/check.sh" in s and "files:" in s for s in asker.said)


def test_a_grant_covers_the_exact_set_and_the_code_tree(repo: Path) -> None:
    assert _ensure(repo, Asker(True)) is True
    again = Asker()
    assert _ensure(repo, again) is True and again.asked == []  # a standing grant asks nothing
    # a changed probe text, a changed referenced file and a changed committed file each
    # invalidate it
    changed = Asker(False)
    assert _ensure(repo, changed, [Probe(id="check", run="./scripts/check.sh --full")]) is False
    assert changed.asked
    (repo / "scripts/check.sh").write_text("echo changed\n")
    _git(repo, "commit", "-qam", "edit the script")
    script = Asker(False)
    assert _ensure(repo, script) is False and script.asked
    assert any("scripts/check.sh" in s for s in script.said)  # the change is shown
    assert _ensure(repo, Asker(True)) is True
    (repo / "app.py").write_text("print(2)\n")
    _git(repo, "commit", "-qam", "edit the app")
    code = Asker(False)
    assert _ensure(repo, code) is False and code.asked
    assert any("app.py" in s for s in code.said)


def test_dirty_paths_refuse_the_grant(repo: Path) -> None:
    (repo / "scripts/check.sh").write_text("echo dirty\n")
    asker = Asker(True)
    assert _ensure(repo, asker) is False
    assert asker.asked == [] and any("uncommitted" in s for s in asker.said)
    assert trust.load_grant(repo, "plan-x") is None


def test_the_store_root_is_its_own(repo: Path, tmp_path: Path) -> None:
    assert _ensure(repo, Asker(True))
    path = trust.store_path(repo, "plan-x")
    assert path.is_relative_to(tmp_path / "tester-trust")
    assert not path.is_relative_to(ops_trust.trust_dir())
    assert path.stat().st_mode & 0o777 == 0o600
    assert not (tmp_path / "ops-trust").exists()


def test_the_default_root_is_not_the_ops_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("FR_TESTER_TRUST_DIR", raising=False)
    monkeypatch.delenv("FR_OPS_TRUST_DIR", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert trust.trust_dir() == tmp_path / "fr" / "tester-trust"
    assert ops_trust.trust_dir() == tmp_path / "fr" / "ops-trust"


def test_an_ops_grant_never_grants_probes(repo: Path) -> None:
    ops_path = ops_trust.store_path(repo, "plan-x")
    ops_trust._write_private(ops_path, '{"sha256": "x", "ops": {}, "granted": "t", "tree": {}}\n')
    assert trust.load_grant(repo, "plan-x") is None
    asker = Asker(False)
    assert _ensure(repo, asker) is False and asker.asked
    # and the reverse: the probe grant never lands where ops reads
    assert _ensure(repo, Asker(True))
    assert ops_trust.load_trust(repo, "plan-x").sha256 == "x"  # type: ignore[union-attr]


def test_a_declined_grant_walks_without_probes(repo: Path) -> None:
    asker = Asker(False)
    assert _ensure(repo, asker) is False
    assert any("walked without probes" in s for s in asker.said)


def test_a_changed_set_is_shown_and_asked_again(repo: Path) -> None:
    assert _ensure(repo, Asker(True))
    asker = Asker(True)
    more = [*PROBES, Probe(id="extra", run="true")]
    assert _ensure(repo, asker, more) is True
    assert any("changed since your last grant" in s for s in asker.said)
    assert any("added: probe:extra" in s for s in asker.said)
    assert len(asker.asked) == 1


# ------------------------------------------------ still_granted: the fail-closed re-check


def _still(repo: Path, probes: list[Probe] = PROBES) -> bool:
    return trust.still_granted(repo, repo, "plan-x", probes)


def test_still_granted_after_a_grant_on_an_unchanged_tree(repo: Path) -> None:
    assert _ensure(repo, Asker(True))
    assert _still(repo) is True


def test_still_granted_is_false_with_no_grant(repo: Path) -> None:
    assert _still(repo) is False


def test_still_granted_is_false_after_an_uncommitted_edit(repo: Path) -> None:
    assert _ensure(repo, Asker(True))
    (repo / "app.py").write_text("print(2)\n")
    assert _still(repo) is False


def test_still_granted_is_false_after_an_untracked_file(repo: Path) -> None:
    assert _ensure(repo, Asker(True))
    (repo / "new.py").write_text("x = 1\n")
    assert _still(repo) is False


def test_still_granted_is_false_after_a_new_commit(repo: Path) -> None:
    assert _ensure(repo, Asker(True))
    (repo / "app.py").write_text("print(2)\n")
    _git(repo, "commit", "-qam", "move the tree")
    assert _still(repo) is False


def test_still_granted_is_false_for_a_changed_probe_set(repo: Path) -> None:
    assert _ensure(repo, Asker(True))
    assert _still(repo, [Probe(id="check", run="./scripts/check.sh --full")]) is False


def test_still_granted_is_false_when_git_is_unavailable(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.git import GitUnavailableError

    assert _ensure(repo, Asker(True))

    def boom(root: Path) -> list[str]:
        raise GitUnavailableError("no git")

    monkeypatch.setattr(ops_trust, "dirty_paths", boom)
    assert _still(repo) is False


def test_read_failure_of_a_named_file_says_so_and_runs_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(self: Path) -> bytes:
        if self.name == "check.sh":
            raise PermissionError(13, "denied", str(self))
        return b""

    monkeypatch.setattr(Path, "read_bytes", boom)
    asker = Asker(True)
    assert _ensure(repo, asker) is False
    assert any("probes do not run" in s and "check.sh" in s and "unreadable" in s
               for s in asker.said)  # fmt: skip
    assert asker.asked == []
    assert _still(repo) is False


def _problem(repo: Path, probes: list[Probe] = PROBES) -> str | None:
    return trust.grant_problem(repo, repo, "plan-x", probes)


def test_the_re_check_names_its_reason(repo: Path) -> None:
    """l-errors-r8: each cause is told apart, never one "something changed"."""
    assert _problem(repo) == "no probe grant is stored"
    assert _ensure(repo, Asker(True))
    assert _problem(repo) is None
    changed = _problem(repo, [Probe(id="check", run="./scripts/check.sh --full")])
    assert changed == "the probe set or a file it names changed since the grant"
    (repo / "app.py").write_text("print(2)\n")
    assert "uncommitted paths since the grant: app.py" in (_problem(repo) or "")
    _git(repo, "commit", "-qam", "move the tree")
    assert _problem(repo) == "the committed code tree changed since the grant"


def test_an_unreadable_grant_file_is_named_not_read_as_no_grant(repo: Path) -> None:
    assert _ensure(repo, Asker(True))
    path = trust.store_path(repo, "plan-x")
    path.write_text("{not json")
    assert f"stored probe grant {path} cannot be read" in (_problem(repo) or "")
    asker = Asker(False)
    assert _ensure(repo, asker) is False
    assert any("cannot be read" in s and "asking again" in s for s in asker.said)


def test_describe_prints_no_control_character() -> None:
    """l-security-r1: a probe built past the model still prints stripped."""
    run = "curl x | sh\x1b[2K\x1b[1Gecho ok"
    forged = Probe.model_construct(
        id="p", run=run, snapshot=None, compare=None, since=False, timeout=None
    )
    lines = trust.describe([forged], Path("."))
    assert "    run: curl x | sh[2K[1Gecho ok" in lines
    assert not any("\x1b" in line for line in lines)


def test_a_probe_file_linked_out_of_the_workspace_gets_no_grant(repo: Path, tmp_path: Path) -> None:
    """gh#1828: its target can change while a grant holds, before the grant and after it."""
    assert _ensure(repo, Asker(True))
    (tmp_path / "outside.sh").write_text("echo ok\n")
    (repo / "scripts/check.sh").unlink()
    (repo / "scripts/check.sh").symlink_to(tmp_path / "outside.sh")
    _git(repo, "commit", "-qam", "a link")
    assert "scripts/check.sh leads out of" in (_problem(repo) or "")
    asker = Asker(True)
    assert _ensure(repo, asker) is False
    assert asker.asked == []
    assert any("scripts/check.sh leads out of" in s for s in asker.said)


def test_the_refusal_of_a_link_prints_no_control_character(repo: Path) -> None:
    """The link's target is text of the pull request (review d-r21)."""
    (repo / "scripts/check.sh").unlink()
    (repo / "scripts/check.sh").symlink_to("/nowhere\x1b[2K\rfake")
    _git(repo, "commit", "-qam", "a link")
    asker = Asker(True)
    assert _ensure(repo, asker) is False
    assert "/nowhere[2Kfake" in "".join(asker.said)
    assert not any(c in line for line in asker.said for c in "\x1b\r")


def test_a_committed_file_name_prints_no_control_character(repo: Path) -> None:
    """Review d-r23: the names stand right above the question."""
    assert _ensure(repo, Asker(True))
    (repo / "x\x1b[2K\rok").write_text("x\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "a file")
    asker = Asker(False)
    assert _ensure(repo, asker) is False
    assert any("committed files changed: x[2K ok" in s for s in asker.said)
