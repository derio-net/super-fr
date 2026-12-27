"""`scripts/release_check.py`: the release workflow's job under `queue.release: train`
(spec 2026-12-09-gates-and-queue R51, R53b, R53c), on a real git repository with a bare
origin; the forge is a recorded fake."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
_spec = importlib.util.spec_from_file_location(
    "release_check", REPO / "scripts" / "release_check.py"
)
assert _spec is not None and _spec.loader is not None
rc = importlib.util.module_from_spec(_spec)
sys.modules["release_check"] = rc
_spec.loader.exec_module(rc)

import version_surfaces as vs  # noqa: E402
from release_program import BOT_EMAIL, BOT_NAME  # noqa: E402

from tests.unit.test_release_forge import _seed  # noqa: E402

pytestmark = pytest.mark.own_artifacts

BASE = "4.23.0"


def _git(repo: Path, *args: str, bot: bool = False) -> str:
    who = (["-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_EMAIL}"] if bot
           else ["-c", "user.name=t", "-c", "user.email=t@example.invalid"])  # fmt: skip
    return subprocess.run(["git", *who, "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
                           *args], cwd=repo, check=True, capture_output=True,
                          text=True).stdout  # fmt: skip


class Forge:
    """`gh`: release and issue calls recorded; an issue list answered from `issues`."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.issues: list[dict[str, Any]] = []
        self.released = False

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        out = ""
        if args[:2] == ["issue", "list"]:
            state = args[args.index("--state") + 1] if "--state" in args else "open"
            out = json.dumps([i for i in self.issues
                              if state == "all" or i.get("state", "OPEN") == "OPEN"])  # fmt: skip
        elif args[:2] == ["release", "view"] and not self.released:
            return subprocess.CompletedProcess(args, 1, "", "release not found")
        return subprocess.CompletedProcess(args, 0, out, "")

    def kinds(self) -> list[str]:
        return [" ".join(c[:2]) for c in self.calls if c[:2] != ["issue", "list"]]


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GITHUB_REPOSITORY", "derio-net/example")
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    clone.mkdir()
    _git(clone, "init", "-q", "-b", "main")
    _git(clone, "remote", "add", "origin", str(origin))
    _seed(clone)
    _git(clone, "add", "-A")
    _git(clone, "commit", "-q", "-m", "base")
    _git(clone, "tag", "-a", f"v{BASE}", "-m", f"v{BASE}")
    _git(clone, "push", "-q", "origin", "main", "--tags")
    # the `fr` branch the release commit's fragments were read at
    _git(clone, "checkout", "-q", "--orphan", "fr")
    _git(clone, "rm", "-rq", "--cached", ".")
    _git(clone, "commit", "-q", "--allow-empty", "-m", "fr")
    _git(clone, "push", "-q", "origin", "fr")
    _git(clone, "checkout", "-q", "-f", "main")
    _git(clone, "fetch", "-q", "origin")
    # a PR that changed an installable path and left a patch fragment: the release's input
    (clone / "packages/demo/src/demo/__init__.py").write_text("X = 1\n")
    (clone / ".changes/fix-a.yaml").write_text("bump: patch\nsummary: a fix\n")
    _git(clone, "add", "-A")
    _git(clone, "commit", "-q", "-m", "fix the thing")
    monkeypatch.chdir(clone)
    return clone


def _fr(repo: Path) -> str:
    return _git(repo, "rev-parse", "origin/fr").strip()


def _release(repo: Path, version: str, *, fr: str = "none", last: str = f"v{BASE}",
             extra: str | None = None, bot: bool = True, waited: str = "none",
             note: str | None = None) -> str:  # fmt: skip
    """The release commit the driver made, whose notes hold *note* (default: the summary of the
    fragment under `.changes/`, or `_frag`'s as a release shows one read from `fr`)."""
    if note is None:
        note = "a fix" if fr == "none" else "` s `"
    vs.write_version(repo, version)
    if extra:
        (repo / extra).write_text("not a release\n")
    if "-rc." not in version and (repo / ".changes/fix-a.yaml").exists():
        _git(repo, "rm", "-q", ".changes/fix-a.yaml")  # a final consumes its fragments
    _git(repo, "add", "-A")
    message = (f"release: v{version}\n\n### Patch changes\n\n- {note}\n\n"
               f"fr-commit: {fr}\nlanded: #1\nlast-final: {last}\nwaited: {waited}")  # fmt: skip
    _git(repo, "commit", "-q", "--cleanup=verbatim", "-m", message, bot=bot)
    return _git(repo, "rev-parse", "HEAD").strip()


def _cmds(forge: Forge, waiting: Callable[[], list[dict[str, object]]] | None = None) -> Any:
    import release_forge

    def decide(repo: Path, facts: Path) -> list[dict[str, object]]:
        return waiting() if waiting else []

    def gh_read(args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, "[]", "")

    return release_forge.Commands(gh=forge, gh_read=gh_read, decide=decide)


def _tag_of(repo: Path, tag: str) -> str:
    return _git(repo, "rev-parse", f"{tag}^{{commit}}").strip()


def test_the_checkers_git_reads_carry_no_forge_credential(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2109: only the tag push authenticates, through gh's credential helper."""
    _release(repo, "4.23.1")
    _git(repo, "tag", "-a", "v4.23.1", "-m", "v4.23.1")
    monkeypatch.setenv("GH_TOKEN", "secret")
    seen: list[tuple[str, bool]] = []
    real = subprocess.run

    def spy(cmd: list[str], **kw: Any) -> Any:
        env = kw.get("env")
        seen.append((cmd[0], "GH_TOKEN" in (os.environ if env is None else env)))
        return real(cmd, **kw)

    monkeypatch.setattr(subprocess, "run", spy)
    assert rc.read_mode(repo) == ("none", 24)
    assert rc.judge(repo, lambda: []).tagged
    assert rc.queue_branch(repo, "origin/main") == 0
    assert rc.owed(repo, _cmds(Forge()), 24) == 0
    assert rc.floor_mismatches(repo, "4.23.1") == []
    _git(repo, "tag", "-d", "v4.23.1")
    seen.clear()
    assert rc.judge(repo, lambda: []).version == "4.23.1"  # reads the fragments of its inputs
    assert seen and set(seen) == {("git", False)}


def test_a_release_tip_that_changes_only_the_version_is_tagged_with_no_suite(repo: Path) -> None:
    sha = _release(repo, "4.23.1")
    forge = Forge()
    assert rc.check(repo, _cmds(forge)) == 0
    assert _tag_of(repo, "v4.23.1") == sha
    created = [c for c in forge.calls if c[:2] == ["release", "create"]]
    assert created and "- a fix" in created[0][created[0].index("--notes") + 1]
    assert "fr-commit" not in created[0][created[0].index("--notes") + 1]


def test_a_failed_tag_push_is_retried_without_pushing_main(repo: Path) -> None:
    import release_forge

    sha = _release(repo, "4.23.1")
    hook = repo.parent / "origin.git" / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    before = _git(repo.parent / "origin.git", "rev-parse", "main")
    forge = Forge()
    with pytest.raises(release_forge.ReleaseError, match="git push v4.23.1 failed"):
        rc.check(repo, _cmds(forge))
    assert "v4.23.1" not in _git(repo, "tag")
    assert "release create" not in forge.kinds()
    hook.unlink()

    assert rc.check(repo, _cmds(forge)) == 0
    assert _tag_of(repo.parent / "origin.git", "v4.23.1") == sha
    assert _git(repo.parent / "origin.git", "rev-parse", "main") == before


def test_a_failed_publication_retries_from_the_tag_without_retagging(repo: Path) -> None:
    import release_forge

    class Unavailable(Forge):
        def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
            if args[:2] == ["release", "create"]:
                return subprocess.CompletedProcess(args, 1, "", "HTTP 502")
            return super().__call__(args)

    _release(repo, "4.23.1")
    with pytest.raises(release_forge.ReleaseError, match="HTTP 502"):
        rc.check(repo, _cmds(Unavailable()))
    tag = _git(repo.parent / "origin.git", "rev-parse", "v4.23.1")
    forge = Forge()
    assert rc.check(repo, _cmds(forge)) == 0
    assert _git(repo, "rev-parse", "v4.23.1") == tag
    (publication,) = [c for c in forge.calls if c[:2] == ["release", "create"]]
    assert publication[2] == "v4.23.1"
    assert "- a fix" in publication[publication.index("--notes") + 1]


def test_an_unreadable_publication_refuses_before_creating_another(repo: Path) -> None:
    import release_forge

    class Unreadable(Forge):
        def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
            if args[:2] == ["release", "view"]:
                return subprocess.CompletedProcess(args, 1, "", "HTTP 401")
            return super().__call__(args)

    _release(repo, "4.23.1")
    _git(repo, "tag", "v4.23.1")
    forge = Unreadable()
    with pytest.raises(release_forge.ReleaseError, match="HTTP 401"):
        rc.check(repo, _cmds(forge))
    assert "release create" not in forge.kinds()


@pytest.mark.parametrize("same_commit", [True, False])
def test_only_a_concurrent_tag_of_the_same_commit_is_accepted(
    repo: Path, same_commit: bool
) -> None:
    import release_forge

    sha = _release(repo, "4.23.1")
    _git(repo, "push", "-q", "origin", "HEAD:main")
    origin = repo.parent / "origin.git"
    _git(origin, "tag", "-a", "v4.23.1", "-m", "concurrent", "main" if same_commit else "main~1")
    forge = Forge()
    forge.released = True
    if same_commit:
        assert rc.check(repo, _cmds(forge)) == 0
        assert _tag_of(origin, "v4.23.1") == sha
    else:
        with pytest.raises(release_forge.ReleaseError, match="git push v4.23.1 failed"):
            rc.check(repo, _cmds(forge))
        assert "v4.23.1" not in _git(repo, "tag")
    assert "release create" not in forge.kinds()


def test_tagging_a_tagged_tip_changes_nothing(repo: Path) -> None:
    _release(repo, "4.23.1")
    assert rc.check(repo, _cmds(Forge())) == 0
    tag = _git(repo, "rev-parse", "v4.23.1").strip()
    forge = Forge()
    forge.released = True
    assert rc.check(repo, _cmds(forge)) == 0
    assert _git(repo, "rev-parse", "v4.23.1").strip() == tag
    assert not [c for c in forge.calls if c[:2] == ["release", "create"]]


@pytest.mark.parametrize(
    ("kw", "why"),
    [
        ({"extra": "evil.txt"}, "changes more than the version"),
        ({"bot": False}, "not made by"),
        ({"fr": "0" * 40}, "is not on origin/fr"),
        ({"version": "99.0.0"}, "its recorded inputs give 4.23.1, not 99.0.0"),
        ({"last": "v4.22.0"}, "the newest final is v4.23.0"),
    ],
)
def test_a_tip_that_fails_a_check_is_not_tagged_and_kept_in_one_issue(
    repo: Path, kw: dict[str, Any], why: str
) -> None:
    _release(repo, kw.pop("version", "4.23.1"), **kw)
    forge = Forge()
    assert rc.check(repo, _cmds(forge)) == 1
    assert "v4.23.1" not in _git(repo, "tag") and "v99" not in _git(repo, "tag")
    (create,) = [c for c in forge.calls if c[:2] == ["issue", "create"]]
    assert why in create[create.index("--body") + 1]
    # the next run edits the same issue, never opens a second
    forge.issues = [{"number": 7, "body": create[create.index("--body") + 1]}]
    assert rc.check(repo, _cmds(forge)) == 1
    assert ["issue", "edit", "7"] == [c for c in forge.calls if c[:2] == ["issue", "edit"]][0][:3]


def test_a_later_pass_closes_the_issue(repo: Path) -> None:
    _release(repo, "4.23.1")
    forge = Forge()
    forge.issues = [{"number": 7, "body": f"{rc.CHECK_MARKER}\nold"}]
    assert rc.check(repo, _cmds(forge)) == 0
    assert any(c[:3] == ["issue", "close", "7"] for c in forge.calls)


def test_a_final_waits_while_a_gate_that_holds_it_waits(repo: Path) -> None:
    _release(repo, "4.23.1")
    forge = Forge()
    assert rc.check(repo, _cmds(forge, lambda: [{"number": 5, "final": ["tester"]}])) == 1
    assert "v4.23.1" not in _git(repo, "tag")
    _git(repo, "reset", "-q", "--hard", "HEAD^")
    _release(repo, "4.23.1-rc.1", waited="#5 tester")  # a candidate does not wait
    assert rc.check(repo, _cmds(Forge(), lambda: [{"number": 5, "final": ["tester"]}])) == 0
    assert "v4.23.1-rc.1" in _git(repo, "tag")


def test_an_untagged_release_followed_by_a_newer_one_of_the_same_number_tags_only_the_newer(
    repo: Path,
) -> None:
    _release(repo, "4.23.1")
    older = _git(repo, "rev-parse", "HEAD").strip()
    msg = _git(repo, "log", "-1", "--format=%B")
    _git(repo, "commit", "-q", "--allow-empty", "--cleanup=verbatim", "-m", msg, bot=True)
    newer = _git(repo, "rev-parse", "HEAD").strip()
    assert rc.check(repo, _cmds(Forge())) == 0
    assert _tag_of(repo, "v4.23.1") == newer != older


def test_a_tip_that_is_no_release_commit_tags_nothing(repo: Path) -> None:
    (repo / "README.md").write_text("# changed\n")
    _git(repo, "commit", "-qam", "docs")
    forge = Forge()
    assert rc.check(repo, _cmds(forge)) == 0
    assert forge.kinds() == []


def test_a_pr_only_titled_like_a_release_is_no_release_commit(repo: Path) -> None:
    """Review t8-a3: a PR squashed under `release: v4.23.1 tidy-up (#7)` is no release
    commit: nothing is tagged and no issue opened. One the release bot made that only starts
    like a release subject is still refused (`test_a_release_subject_that_names_no_version`)."""
    (repo / "README.md").write_text("# changed\n")
    _git(repo, "commit", "-qam", "release: v4.23.1 tidy-up (#7)")
    forge = Forge()
    assert rc.check(repo, _cmds(forge)) == 0
    assert forge.kinds() == []


def test_a_pr_titled_like_a_release_may_sit_anywhere_on_a_queue_branch(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD").strip()
    (repo / "README.md").write_text("# pr\n")
    _git(repo, "commit", "-qam", "release: v4.23.1 tidy-up (#7)")
    (repo / "README.md").write_text("# after\n")
    _git(repo, "commit", "-qam", "after it")
    assert rc.queue_branch(repo, base) == 0


def test_the_daily_run_opens_and_closes_one_owed_issue(repo: Path) -> None:
    (repo / "packages/demo/src/demo/__init__.py").write_text("X = 2\n")
    _git(repo, "commit", "-qam", "feat: x")
    forge = Forge()
    later = datetime.now(UTC) + timedelta(hours=30)
    assert rc.owed(repo, _cmds(forge), 24, now=later) == 0
    assert any(c[:2] == ["issue", "create"] for c in forge.calls)
    forge = Forge()
    forge.issues = [{"number": 9, "body": f"{rc.OWED_MARKER}\nx"}]
    assert rc.owed(repo, _cmds(forge), 24, now=datetime.now(UTC)) == 0  # not yet owed
    assert any(c[:3] == ["issue", "close", "9"] for c in forge.calls)


def test_a_release_commit_is_accepted_only_as_a_queue_branchs_last_commit(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD").strip()
    (repo / "README.md").write_text("# pr\n")
    _git(repo, "commit", "-qam", "a PR")
    _release(repo, "4.23.1")
    assert rc.queue_branch(repo, base) == 0
    (repo / "README.md").write_text("# after\n")
    _git(repo, "commit", "-qam", "after the release")
    assert rc.queue_branch(repo, base) == 1


@pytest.mark.parametrize(
    ("text", "want"),
    [
        (None, ("none", 24)),
        ("queue:\n  release: train\n  release_owed_hours: 6\n", ("train", 6)),
        ("tiers: []\n", ("none", 24)),
        ("queue:\n  ci: push\n", ("none", 24)),
        ("queue:\n  release: null\n", ("none", 24)),
    ],
)
def test_the_mode_is_read_from_fr_config(
    repo: Path, text: str | None, want: tuple[str, int]
) -> None:
    if text is not None:
        _config(repo, text)
    # The checked-out copy (including a manual dispatch from another ref) is never the input.
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr/triage.yaml").write_text("queue: {release: workflow}\n")
    assert rc.read_mode(repo) == want


def _config(repo: Path, text: str) -> None:
    _git(repo, "checkout", "-q", "--orphan", "fr-config")
    _git(repo, "rm", "-rq", "--cached", ".")
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr/triage.yaml").write_text(text)
    _git(repo, "add", ".fr/triage.yaml")
    _git(repo, "commit", "-qm", "config")
    _git(repo, "push", "-q", "origin", "fr-config")
    _git(repo, "checkout", "-q", "-f", "main")
    _git(repo, "fetch", "-q", "origin")


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("queue: {release: trian}\n", "trian"),
        ("queue: {release: workflow}\n", r"retired.*release: train.*release: none"),
        ("queue: [", "not valid YAML"),
        ("[]", "not a mapping"),
        ("queue: {release: train, release_owed_hours: false}\n", "release_owed_hours"),
    ],
)
def test_an_unreadable_or_retired_mode_refuses(repo: Path, text: str, why: str) -> None:
    _config(repo, text)
    with pytest.raises(rc.ReleaseError, match=why):
        rc.read_mode(repo)


def test_a_candidate_whose_waited_trailer_says_none_is_not_the_programs(repo: Path) -> None:
    """p10-r3: with nothing waiting the program makes the final, so an RC is refused."""
    _release(repo, "4.23.1-rc.1")
    verdict = rc.judge(repo, lambda: [])
    assert verdict.version is None and "give 4.23.1, not 4.23.1-rc.1" in verdict.why


def test_an_asked_number_recorded_by_the_program_is_tagged(repo: Path) -> None:
    """p10-r3: the `asked:` trailer is the program's input too, judged by the same rules."""
    vs.write_version(repo, "5.0.0")
    _git(repo, "rm", "-q", ".changes/fix-a.yaml")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--cleanup=verbatim", "-m", "release: v5.0.0\n\n- a fix\n\n"
         "fr-commit: none\nlast-final: v4.23.0\nwaited: none\nasked: 5.0.0", bot=True)  # fmt: skip
    assert rc.judge(repo, lambda: []).version == "5.0.0"


def test_the_published_notes_are_the_tags_commit_without_any_fr_trailer(repo: Path) -> None:
    """Review p10-r6: notes come from the tag's own commit, every fr trailer stripped, so an
    older commit of the same subject never lends its body."""
    import release_forge

    _release(repo, "4.23.1", waited="none")
    msg = _git(repo, "log", "-1", "--format=%B")
    _git(repo, "commit", "-q", "--allow-empty", "--cleanup=verbatim", "-m",
         msg.replace("- a fix", "- notes mention fr-queue-v1: in prose\nfr-queue-v1: example")
         + '\n\nfr-queue-v1: {"previous":"' + "a" * 40 + '","only":false}', bot=True)  # fmt: skip
    _git(repo, "tag", "-a", "v4.23.1", "-m", "v4.23.1")
    notes = release_forge.release_notes(repo, "v4.23.1")
    assert notes == (
        "### Patch changes\n\n- notes mention fr-queue-v1: in prose\nfr-queue-v1: example"
    )
    for trailer in ("fr-commit:", "landed:", "last-final:", "waited:", "asked:"):
        assert trailer not in notes


def test_the_owed_age_is_counted_from_the_landing_on_main(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p10-r5: a branch of old commits merged today owes a release from today."""
    _git(repo, "checkout", "-q", "-b", "old")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-01-01T00:00:00+00:00")
    (repo / "packages/demo/src/demo/__init__.py").write_text("X = 3\n")
    _git(repo, "commit", "-qam", "an old change")
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "tag", "-a", "v4.23.1-rc.1", "-m", "rc")  # the fixture's fix is released
    _git(repo, "merge", "-q", "--no-ff", "-m", "Merge the old branch", "old")
    forge = Forge()
    assert rc.owed(repo, _cmds(forge), 24, now=datetime.now(UTC)) == 0
    assert not any(c[:2] == ["issue", "create"] for c in forge.calls)


# -- the judge's other refusals (lens l-tests-r2) ----------------------------------------------


def _refusal(repo: Path, cmds: Any) -> str:
    forge = cmds.gh
    assert rc.check(repo, cmds) == 1
    (create,) = [c for c in forge.calls if c[:2] == ["issue", "create"]]
    return str(create[create.index("--body") + 1])


def test_a_release_tip_with_two_parents_is_refused(repo: Path) -> None:
    _release(repo, "4.23.1")
    side = _git(repo, "rev-parse", "HEAD~2").strip()
    message = _git(repo, "log", "-1", "--format=%B")
    merge = _git(repo, "commit-tree", "HEAD^{tree}", "-p", "HEAD^", "-p", side, "-m",
                 message, bot=True).strip()  # fmt: skip
    _git(repo, "reset", "-q", "--hard", merge)
    assert "not a single-parent commit" in _refusal(repo, _cmds(Forge()))
    assert "v4.23.1" not in _git(repo, "tag")


def test_a_final_whose_waiting_read_fails_is_refused_as_unknown(repo: Path) -> None:
    import release_forge

    _release(repo, "4.23.1")

    def broken() -> list[dict[str, object]]:
        raise release_forge.GateStateUnknownError("the merged-PR read failed: HTTP 502")

    why = _refusal(repo, _cmds(Forge(), broken))
    assert "what waits on a gate is unknown" in why and "HTTP 502" in why
    assert "v4.23.1" not in _git(repo, "tag")


def test_a_version_tagged_on_another_commit_is_refused(repo: Path) -> None:
    _git(repo, "tag", "-a", "v4.23.1-rc.1", "-m", "v4.23.1-rc.1", "HEAD")
    _release(repo, "4.23.1-rc.1")
    assert "v4.23.1-rc.1 names another commit already" in _refusal(repo, _cmds(Forge()))


def test_a_release_subject_that_names_no_version_is_refused(repo: Path) -> None:
    _git(repo, "commit", "-q", "--allow-empty", "-m", "release: vnext", bot=True)
    assert "`release: vnext` names no version" in _refusal(repo, _cmds(Forge()))


# -- the tag-time floor check (spec 2026-09-26-version-bump-churn §3.E) ------------------------

FLOOR_FILE = "packages/demo/src/demo/new.py"


def _floor(repo: Path, lower: str, path: str = FLOOR_FILE) -> None:
    """A PR that adds a hand-written `fr_version` floor naming *lower*."""
    (repo / path).write_text(f'SCOPE_FR_VERSION = ">={lower},<5.0.0"\n')
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "floor PR")


def _creates(forge: Forge) -> list[list[str]]:
    return [c for c in forge.calls if c[:2] == ["issue", "create"]]


def test_a_floor_naming_the_wrong_release_still_tags_then_fails_and_files_an_issue(
    repo: Path,
) -> None:
    # A PR guessed 4.24.0 (a minor), but only a patch fragment landed: this releases 4.23.1.
    _floor(repo, "4.24.0")
    sha = _release(repo, "4.23.1")
    forge = Forge()
    code = rc.check(repo, _cmds(forge))
    assert code == rc.EXIT_FLOOR
    assert code not in (0, 1)
    assert _tag_of(repo, "v4.23.1") == sha  # the number itself is right, so it tags
    assert _tag_of(repo.parent / "origin.git", "v4.23.1") == sha
    assert len([c for c in forge.calls if c[:2] == ["release", "create"]]) == 1
    (issue,) = _creates(forge)
    title, body = issue[issue.index("--title") + 1], issue[issue.index("--body") + 1]
    assert "4.23.1" in title
    assert f"{FLOOR_FILE}:1" in body
    assert ">=4.24.0" in body and ">=4.23.1" in body
    assert rc.CHECK_MARKER not in body  # its own issue: a later pass never closes it


@pytest.mark.parametrize("state", ["OPEN", "CLOSED"])
def test_a_rerun_over_a_reported_floor_mismatch_is_a_no_op(repo: Path, state: str) -> None:
    """First-tag semantics: the mismatch fails and is reported once. A later run (the daily
    timer, a rerun) over the tagged, published, reported tip exits 0 and writes nothing,
    whether the report is still open or was closed."""
    _floor(repo, "4.24.0")
    _release(repo, "4.23.1")
    first = Forge()
    assert rc.check(repo, _cmds(first)) == rc.EXIT_FLOOR
    (issue,) = _creates(first)
    tag = _git(repo, "rev-parse", "v4.23.1").strip()

    again = Forge()
    again.released = True
    again.issues = [{"number": 8, "body": issue[issue.index("--body") + 1], "state": state}]
    assert rc.check(repo, _cmds(again)) == 0
    assert _git(repo, "rev-parse", "v4.23.1").strip() == tag
    assert [k for k in again.kinds() if k.startswith(("issue", "pr", "release create"))] == []


def test_a_rerun_whose_floor_report_is_missing_files_it_once(repo: Path) -> None:
    """A run that tagged and published but did not report (interrupted, or the issue write
    failed) is completed by the next run: it files the report once and fails; the run after
    finds it and is a no-op."""
    _floor(repo, "4.24.0")
    _release(repo, "4.23.1")
    _git(repo, "tag", "-a", "v4.23.1", "-m", "v4.23.1")  # tagged and published, not reported
    forge = Forge()
    forge.released = True
    assert rc.check(repo, _cmds(forge)) == rc.EXIT_FLOOR
    (issue,) = _creates(forge)
    assert f"{FLOOR_FILE}:1: >=4.24.0 should be >=4.23.1" in issue[issue.index("--body") + 1]
    assert "release create" not in forge.kinds()

    after = Forge()
    after.released = True
    after.issues = [{"number": 9, "body": issue[issue.index("--body") + 1]}]
    assert rc.check(repo, _cmds(after)) == 0
    assert [k for k in after.kinds() if k.startswith("issue")] == []


def test_a_floor_naming_the_released_version_passes(repo: Path) -> None:
    _floor(repo, "4.23.1")
    _release(repo, "4.23.1")
    forge = Forge()
    assert rc.check(repo, _cmds(forge)) == 0
    assert "v4.23.1" in _git(repo, "tag")
    assert _creates(forge) == []


def test_a_historical_floor_never_trips_the_release_check(repo: Path) -> None:
    _floor(repo, "4.20.0", "packages/demo/src/demo/__init__.py")  # at or below the base
    _release(repo, "4.23.1")
    forge = Forge()
    assert rc.check(repo, _cmds(forge)) == 0
    assert _creates(forge) == []


def test_a_floor_added_before_the_previous_final_is_not_judged(repo: Path) -> None:
    """Only floors added since the previous final count: one the v4.23.0 tree already held,
    however far above the release it is, is not this release's to name."""
    fix = _git(repo, "rev-parse", "HEAD").strip()
    _git(repo, "reset", "-q", "--hard", f"v{BASE}")
    _floor(repo, "9.0.0")
    _git(repo, "tag", "-f", "-a", f"v{BASE}", "-m", f"v{BASE}")
    _git(repo, "cherry-pick", fix)
    _release(repo, "4.23.1")
    forge = Forge()
    assert rc.check(repo, _cmds(forge)) == 0
    assert "v4.23.1" in _git(repo, "tag")
    assert _creates(forge) == []


@pytest.mark.parametrize(("lower", "code"), [("4.23.1", 0), ("4.24.0", 3)])
def test_a_candidate_judges_its_floors_against_the_final_it_precedes(
    repo: Path, lower: str, code: int
) -> None:
    _floor(repo, lower)
    _release(repo, "4.23.1-rc.1", waited="#5 tester")
    forge = Forge()
    assert rc.check(repo, _cmds(forge, lambda: [{"number": 5, "final": ["tester"]}])) == code
    assert "v4.23.1-rc.1" in _git(repo, "tag")
    if code == 0:
        assert _creates(forge) == []
    else:
        (issue,) = _creates(forge)
        body = issue[issue.index("--body") + 1]
        assert f"{FLOOR_FILE}:1: >=4.24.0 should be >=4.23.1`" in body


# -- the fragment that was reviewed (spec 2026-12-batch-release-fragment-pin R1 to R3, R5) ------

FEATURE = "features/2026-12/a"


class FrLog:
    """The `fr` branch of the clone, pushed to origin, and its push log as the forge keeps it."""

    def __init__(self, repo: Path) -> None:
        from fr.ghclient import HeadChange

        self.repo = repo
        self.moves = [HeadChange("2026-12-20T09:00:00Z", "0" * 40, _fr(repo), False)]

    def push(self, at: str, files: dict[str, str], dated: str = "") -> str:
        from fr.ghclient import HeadChange

        _git(self.repo, "checkout", "-q", "fr")
        for rel, text in files.items():
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text(text)
        _git(self.repo, "add", "-A")
        env = {**os.environ, "GIT_COMMITTER_DATE": dated or at, "GIT_AUTHOR_DATE": dated or at}
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                        "commit.gpgsign=false", "commit", "-q", "-m", "fr"], cwd=self.repo,
                       check=True, env=env)  # fmt: skip
        _git(self.repo, "push", "-q", "origin", "fr")
        _git(self.repo, "checkout", "-q", "-f", "main")
        _git(self.repo, "fetch", "-q", "origin")
        sha = _fr(self.repo)
        self.moves.insert(0, HeadChange(at, self.moves[0].after, sha, False))
        return sha

    def merged(
        self, prs: list[dict[str, object]], earlier: dict[str, list[dict[str, Any]]] | None = None
    ) -> Callable[[str], list[dict[str, object]]]:
        """The check's `merged`: `release_forge.placed_prs` over this log, fr run in process."""
        import release_forge

        from tests.unit.release_fragments_support import gh_reads, place_in_process

        cmds = release_forge.Commands(gh=Forge(), gh_read=gh_reads(self.moves, earlier or {}),
                                      place=place_in_process)  # fmt: skip
        return lambda fr_commit: release_forge.placed_prs(self.repo, cmds, prs, fr_commit)


def _frag(bump: str, summary: str = "s") -> dict[str, str]:
    from tests.unit.release_fragments_support import feature, fragment

    return {f"{FEATURE}/feature.yaml": feature("feat/a"),
            f"{FEATURE}/change.yaml": fragment(bump, summary)}  # fmt: skip


def _pr(number: int, at: str, **extra: object) -> dict[str, object]:
    return {"number": number, "headRefName": "feat/a", "isCrossRepository": False,
            "mergedAt": at, **extra}  # fmt: skip


def test_the_check_reads_the_fragment_at_the_merge(repo: Path) -> None:
    log = FrLog(repo)
    log.push("2026-12-20T10:00:00Z", _frag("patch"))
    # edited after the merge, in a commit dated before it
    cap = log.push("2026-12-20T12:00:00Z", _frag("major"), dated="2026-12-20T09:30:00Z")
    _release(repo, "4.23.1", fr=cap)
    verdict = rc.judge(repo, lambda: [], log.merged([_pr(1, "2026-12-20T11:00:00Z")]))
    assert verdict.version == "4.23.1", verdict
    # the same tip released at the edited fragment's number is refused
    _git(repo, "reset", "-q", "--hard", "HEAD^")
    _release(repo, "5.0.0", fr=cap)
    verdict = rc.judge(repo, lambda: [], log.merged([_pr(1, "2026-12-20T11:00:00Z")]))
    assert verdict.version is None and "give 4.23.1, not 5.0.0" in verdict.why


def test_a_pr_that_cannot_be_placed_is_not_tagged(repo: Path) -> None:
    log = FrLog(repo)
    cap = log.push("2026-12-20T10:00:00Z", _frag("patch"))
    _release(repo, "4.23.1", fr=cap)
    verdict = rc.judge(repo, lambda: [], log.merged([_pr(7, "the day after")]))
    assert verdict.version is None
    assert "its recorded inputs cannot be read" in verdict.why and "PR #7" in verdict.why


@pytest.mark.parametrize("cause", ["invalid", "unread"])
def test_a_fragment_the_check_cannot_read_is_not_tagged(
    repo: Path, monkeypatch: pytest.MonkeyPatch, cause: str
) -> None:
    """l-tests-r6: a verdict, which `check` files as its issue, never a traceback."""
    import changes

    log = FrLog(repo)
    cap = log.push("2026-12-20T10:00:00Z", _frag("huge" if cause == "invalid" else "patch"))
    _release(repo, "4.23.1", fr=cap)
    if cause == "unread":

        def fails(*a: object) -> object:
            raise changes.GitReadError("#7 (feat/a): bad object")

        monkeypatch.setattr(changes, "load_released", fails)
    verdict = rc.judge(repo, lambda: [], log.merged([_pr(7, "2026-12-20T11:00:00Z")]))
    assert verdict.version is None
    assert "its recorded inputs cannot be read" in verdict.why and "#7 (feat/a)" in verdict.why


def test_a_fragment_left_out_is_named_by_the_check(repo: Path) -> None:
    log = FrLog(repo)
    cap = log.push("2026-12-20T10:00:00Z", _frag("patch"))
    _release(repo, "4.23.1", fr=cap)
    earlier = {"feat/a": [_pr(1, "2026-12-20T10:30:00Z")]}
    verdict = rc.judge(repo, lambda: [], log.merged([_pr(2, "2026-12-20T11:00:00Z")], earlier))
    assert verdict.version is None and "give no release" in verdict.why
    assert verdict.notes == ("left out: #2 (feat/a), whose fragment is the earlier PR's from "
                             "that head",)  # fmt: skip


def test_the_check_prints_the_prs_left_out(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R3, through `check` and its own forge reads."""
    import release_forge

    from tests.unit.release_fragments_support import gh_reads, place_in_process

    log = FrLog(repo)
    cap = log.push("2026-12-20T10:00:00Z", _frag("patch"))
    _release(repo, "4.23.1", fr=cap)
    reads = gh_reads(log.moves, {"feat/a": [_pr(1, "2026-12-20T10:30:00Z")]})

    def read(args: list[str]) -> subprocess.CompletedProcess[str]:
        if args[:2] == ["pr", "list"] and "--head" not in args:
            merged = json.dumps([_pr(2, "2026-12-20T11:00:00Z")])
            return subprocess.CompletedProcess(args, 0, merged, "")
        return reads(args)

    cmds = release_forge.Commands(gh=Forge(), gh_read=read, place=place_in_process)
    assert rc.check(repo, cmds) == 1
    (create,) = [c for c in cmds.gh.calls if c[:2] == ["issue", "create"]]
    body = create[create.index("--body") + 1]
    assert "left out: #2 (feat/a), whose fragment is the earlier PR's from that head" in body
    assert "install fr from main on the driver's host" in body  # it would read them again
    out = capsys.readouterr().out
    assert "left out: #2 (feat/a), whose fragment is the earlier PR's from that head" in out


def test_a_candidate_and_its_final_read_the_same_fragment(repo: Path) -> None:
    """R1: the fragment is never read later than the first release that holds the PR, so an
    edit between a slot's build and its landing push changes nothing."""
    log = FrLog(repo)
    built = log.push("2026-12-20T10:00:00Z", _frag("patch"))
    landing = _git(repo, "rev-parse", "HEAD").strip()  # the PR's landing commit
    _release(repo, "4.23.1-rc.1", fr=built)
    _git(repo, "tag", "-a", "v4.23.1-rc.1", "-m", "v4.23.1-rc.1")
    cap = log.push("2026-12-20T11:00:00Z", _frag("major", "edited after the build"))
    _release(repo, "4.23.1", fr=cap)
    # the forge dates the train's PR by its landing push, after the edit
    pr = _pr(1, "2026-12-20T12:00:00Z", landing=landing)
    verdict = rc.judge(repo, lambda: [], log.merged([pr]))
    assert verdict.version == "4.23.1", verdict


# -- the notes are the ones the check reads (review p1-r30) --------------------------------------


@pytest.mark.parametrize("version", ["4.23.1", "4.23.1-rc.1"])
def test_notes_nobody_reviewed_are_not_tagged(repo: Path, version: str) -> None:
    """A driver one release behind read the fragment at the `fr` tip: the bump is the same, and
    the text is the one an edit after the merge left."""
    log = FrLog(repo)
    log.push("2026-12-20T10:00:00Z", _frag("patch", "reviewed"))
    cap = log.push("2026-12-20T12:00:00Z", _frag("patch", "NOBODY REVIEWED THIS"))
    waited = "none" if version == "4.23.1" else "#1 tester"
    merged = log.merged([_pr(1, "2026-12-20T11:00:00Z")])
    _release(repo, version, fr=cap, note="` NOBODY REVIEWED THIS `", waited=waited)
    verdict = rc.judge(repo, lambda: [], merged)
    assert verdict.version is None
    assert "` NOBODY REVIEWED THIS ` (PR #1)" in verdict.why
    assert "install fr from main on the driver's host" in verdict.why
    _git(repo, "reset", "-q", "--hard", "HEAD^")
    _release(repo, version, fr=cap, note="` reviewed `", waited=waited)
    assert rc.judge(repo, lambda: [], merged).version == version


@pytest.mark.parametrize("version", ["4.23.1", "4.23.1-rc.1"])
def test_a_release_refused_for_its_notes_is_made_again_with_its_number(
    repo: Path, tmp_path: Path, version: str
) -> None:
    """Review p1-r34: main's files say the number already, so the release changes no file; the
    next train makes it from the reviewed fragments, on the PR it lands, and it is tagged."""
    import release_program

    log = FrLog(repo)
    log.push("2026-12-20T10:00:00Z", _frag("patch", "reviewed"))
    cap = log.push("2026-12-20T12:00:00Z", _frag("patch", "BAD"))
    merged = log.merged([_pr(1, "2026-12-20T11:00:00Z")])
    waits = [{"number": 1, "gates": ["tester"], "final": ["tester"]}] if "rc" in version else []
    _release(repo, version, fr=cap, note="` BAD `", waited="#1 tester" if waits else "none")
    assert rc.judge(repo, lambda: waits, merged).version is None

    (repo / "README.md").write_text("# the next PR\n")
    _git(repo, "commit", "-qam", "docs (#2)")
    facts = tmp_path / "facts.json"
    facts.write_text(json.dumps({
        "schema": 1, "prs": merged(cap), "fr_sha": cap, "environments": None, "waiting": waits,
        "tags": {t: _tag_of(repo, t) for t in _git(repo, "tag").split()}}))  # fmt: skip
    assert release_program.run(repo, facts)["version"] == version
    verdict = rc.judge(repo, lambda: waits, merged)
    assert verdict.version == version, verdict.why


def test_a_note_that_is_no_prs_is_refused_and_a_missing_one_is_not(repo: Path) -> None:
    log = FrLog(repo)
    cap = log.push("2026-12-20T10:00:00Z", _frag("patch"))
    merged = log.merged([_pr(1, "2026-12-20T11:00:00Z")])
    _release(repo, "4.23.1", fr=cap, note="` s `\n- ` made up `")
    why = rc.judge(repo, lambda: [], merged).why
    assert "` made up `" in why and "PR #" not in why
    _git(repo, "reset", "-q", "--hard", "HEAD^")
    _release(repo, "4.23.1", fr=cap, note="").strip()
    assert rc.judge(repo, lambda: [], merged).version is None  # an empty line is no summary
    _git(repo, "commit", "-q", "--amend", "--cleanup=verbatim", "-m",
         f"release: v4.23.1\n\nfr-commit: {cap}\nlast-final: v{BASE}\nwaited: none",
         bot=True)  # fmt: skip
    assert rc.judge(repo, lambda: [], merged).version == "4.23.1"


def test_a_note_under_repo_is_held_to_the_fragments_it_consumed(repo: Path) -> None:
    _release(repo, "4.23.1", note="something else")
    verdict = rc.judge(repo, lambda: [])
    assert verdict.version is None and "something else" in verdict.why
    assert "install fr" not in verdict.why  # the driver read no fr branch
