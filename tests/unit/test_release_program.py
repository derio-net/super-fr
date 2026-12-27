"""`scripts/release_program.py`: a tree and facts in, a release commit or none out (spec
2026-12-09-gates-and-queue R56, R35a), and the queue's `release: train` settings.

Every case runs on a temp git repo seeded with a minimal copy of the version surfaces, never
this checkout. The program runs as the wave driver runs it: a separate process with no forge
credential in its environment and a `gh` on PATH that fails, so a forge read would show.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.feature_kind import FeatureFile, render_feature
from fr.triage.model import QueueBlock
from fr.triage.queue_exec import queue_config, queue_refusal
from pydantic import ValidationError

from tests.unit.test_release_forge import _seed

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
PROGRAM = REPO / "scripts" / "release_program.py"
BASE = "4.23.0"
BOT = "github-actions[bot]"
VERSION_FILES = {
    "pyproject.toml",
    "packages/demo/pyproject.toml",
    "packages/fr-opencode-plugin/package.json",
    "packages/fr-harness-core/package.json",
    "packages/fr-omp-extension/package.json",
    "plugins/super-fr/.claude-plugin/plugin.json",
    ".claude-plugin/marketplace.json",
    "uv.lock",
}


def _git(repo: Path, *args: str, when: str | None = None) -> str:
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1"}
    if when:
        env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True, text=True, env=env,
    ).stdout.strip()  # fmt: skip


def _commit(
    repo: Path, files: dict[str, str], message: str = "change", when: str | None = None
) -> str:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(text.encode("utf-8", "surrogateescape"))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message, when=when)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _seed(root)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    return root


def _tags(tree: Path, *names: str) -> dict[str, str]:
    """Every `name` as a tag at HEAD of *tree*, by its commit (fr reads them from the forge's
    git side and hands them over; the tree need hold no tag ref)."""
    head = _git(tree, "rev-parse", "HEAD")
    return dict.fromkeys(names, head)


def _bare_env(tmp_path: Path) -> dict[str, str]:
    """No forge credential, a `gh` that fails, an empty HOME: the driver's environment."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    gh = bin_dir / "gh"
    gh.write_text("#!/bin/sh\necho 'gh must not run' >&2\nexit 97\n")
    gh.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
    }


def _run(tmp_path: Path, tree: Path, facts: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    path = tmp_path / "facts.json"
    path.write_text(json.dumps({"schema": 1, "prs": [], "fr_sha": None,
                                "environments": None, **facts}))  # fmt: skip
    done = subprocess.run(
        [sys.executable, str(PROGRAM), "--tree", str(tree), "--facts", str(path)],
        capture_output=True, text=True, env=_bare_env(tmp_path), cwd=tmp_path,
    )  # fmt: skip
    assert "gh must not run" not in done.stderr
    return done.returncode, json.loads(done.stdout)


WAITS = [{"number": 7, "gates": ["tester"], "final": ["tester"]}]
CLOSEOUT_ONLY = [{"number": 8, "gates": ["tester@dev"], "final": []}]


@pytest.mark.parametrize(
    ("waiting", "fragment", "tags", "changed", "want"),
    [
        # nothing waits, a fragment is pending: the final, bumped from the last final tag
        ([], "minor", ["v4.23.0"], True, ("final", "4.24.0")),
        # nothing waits, no fragment, the newest tag is a candidate: its final
        ([], None, ["v4.23.0", "v4.24.0-rc.1"], False, ("final", "4.24.0")),
        # nothing waits, nothing pending, the newest tag a final: none
        ([], None, ["v4.23.0"], True, ("none", None)),
        # a holding instance waits and something installable changed: a candidate
        (WAITS, "minor", ["v4.23.0"], True, ("rc", "4.24.0-rc.1")),
        # the gate state cannot be read: a candidate, never a final
        (None, "minor", ["v4.23.0"], True, ("rc", "4.24.0-rc.1")),
        # a candidate exists: the next number
        (WAITS, "minor", ["v4.23.0", "v4.24.0-rc.1"], True, ("rc", "4.24.0-rc.2")),
        # one waits but nothing installable changed since the newest tag: none
        (WAITS, "minor", ["v4.23.0", "v4.24.0-rc.1"], False, ("none", None)),
        # an instance that holds the close-out only does not hold the final (R36b)
        (CLOSEOUT_ONLY, "patch", ["v4.23.0"], True, ("final", "4.23.1")),
        # the number comes from the tags, never from the version files (which say 4.23.0)
        ([], "patch", ["v4.23.0", "v4.30.0"], True, ("final", "4.30.1")),
    ],
)
def test_the_rule_decides_final_candidate_or_none(
    tmp_path: Path,
    tree: Path,
    waiting: list[dict[str, Any]] | None,
    fragment: str | None,
    tags: list[str],
    changed: bool,
    want: tuple[str, str | None],
) -> None:
    tagged = _tags(tree, *tags)
    if fragment is not None:
        _commit(tree, {".changes/feat-x.yaml": f"bump: {fragment}\nsummary: a change\n"})
    if changed:
        _commit(tree, {"packages/demo/src/demo/new.py": "X = 1\n"})
    before = _git(tree, "rev-parse", "HEAD")
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": waiting})
    assert code == 0, answer
    assert (answer["release"], answer["version"]) == want
    if want[0] == "none":
        assert answer["commit"] is None and answer["message"] is None
        assert _git(tree, "rev-parse", "HEAD") == before
        return
    head = _git(tree, "rev-parse", "HEAD")
    assert answer["commit"] == head and _git(tree, "rev-parse", "HEAD^") == before
    # the driver commits the files the program left, with the message it answers
    assert answer["message"] == _git(tree, "log", "-1", "--format=%B", "HEAD")
    changed_paths = set(_git(tree, "diff", "--name-only", "HEAD^", "HEAD").split())
    consumed = {".changes/feat-x.yaml"} if want[0] == "final" and fragment else set()
    assert changed_paths <= VERSION_FILES | consumed and "pyproject.toml" in changed_paths
    assert _git(tree, "log", "-1", "--format=%an %cn") == f"{BOT} {BOT}"
    assert _git(tree, "status", "--porcelain") == ""


def test_the_commit_carries_its_trailers(tmp_path: Path, tree: Path) -> None:
    tagged = _tags(tree, "v4.23.0")
    _commit(tree, {".changes/feat-x.yaml": "bump: minor\nsummary: a change\n"})
    _commit(tree, {"packages/demo/src/demo/new.py": "X = 1\n"})
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": WAITS})
    assert code == 0, answer
    body = _git(tree, "log", "-1", "--format=%B")
    assert body.startswith("release: v4.24.0-rc.1\n")
    assert "fr-commit: none" in body.splitlines()
    assert "last-final: v4.23.0" in body.splitlines()
    assert "waited: #7 tester" in body.splitlines()
    assert answer["waited"] == "#7 tester" and answer["last_final"] == "v4.23.0"


def test_the_gate_state_unknown_is_said_in_the_trailer(tmp_path: Path, tree: Path) -> None:
    tagged = _tags(tree, "v4.23.0")
    _commit(tree, {".changes/feat-x.yaml": "bump: patch\nsummary: a change\n"})
    _commit(tree, {"packages/demo/src/demo/new.py": "X = 1\n"})
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": None})
    assert code == 0 and answer["release"] == "rc"
    assert "waited: unknown" in _git(tree, "log", "-1", "--format=%B").splitlines()


NEW = "features/2026-12/new"


def _fr(tree: Path, *changes: str) -> list[str]:
    """Commits on an `fr` branch of *tree*, each setting the fragment of `feat/new` to one of
    *changes* (`bump summary`), dated misleadingly early; HEAD is back on main after."""
    main = _git(tree, "rev-parse", "HEAD")
    _git(tree, "checkout", "-q", "--orphan", "fr")
    _git(tree, "rm", "-rqf", "--cached", ".")
    for p in list(tree.iterdir()):
        if p.name != ".git":
            subprocess.run(["rm", "-rf", str(p)], check=True)
    feature = render_feature(FeatureFile(fr_schema=1, branch="feat/new", fork=None))
    shas = []
    for change in changes:
        bump, summary = change.split(" ", 1)
        shas.append(_commit(tree, {f"{NEW}/feature.yaml": feature, f"{NEW}/change.yaml":
                                   f"schema_version: 1\nbump: {bump}\nsummary: {summary}\n"},
                            when="2026-01-01T00:00:00Z"))  # fmt: skip
    _git(tree, "checkout", "-q", "-f", main)
    return shas


def _placed(**extra: Any) -> dict[str, Any]:
    return {"number": 9, "headRefName": "feat/new", "isCrossRepository": False,
            "mergedAt": "2026-12-02T00:00:00Z", **extra}  # fmt: skip


def test_quiet_fragments_are_read_where_each_record_places_them(tmp_path: Path, tree: Path) -> None:
    tagged = _tags(tree, "v4.23.0")
    _commit(tree, {"packages/demo/src/demo/new.py": "X = 1\n"})
    at_merge, edited = _fr(tree, "minor the new thing", "major edited after the merge")
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": [], "fr_sha": edited,
                                         "prs": [_placed(frCommit=at_merge)]})  # fmt: skip
    assert code == 0, answer
    assert (answer["release"], answer["version"]) == ("final", "4.24.0")
    body = _git(tree, "log", "-1", "--format=%B")
    assert f"fr-commit: {edited}" in body.splitlines() and "the new thing" in body
    assert "edited after" not in body and answer["notes"] == []
    # under quiet nothing is deleted: the commit holds the version values alone
    assert set(_git(tree, "diff", "--name-only", "HEAD^", "HEAD").split()) <= VERSION_FILES


@pytest.mark.parametrize(
    ("slot", "said"),
    [([12, 13], "landed: #12 #13"), ([], "landed: none"), (None, None)],
)
def test_the_commit_records_the_prs_of_its_slot(
    tmp_path: Path, tree: Path, slot: list[int] | None, said: str | None
) -> None:
    """spec 2026-12-batch-release-fragment-pin R1: `fr.release_fragments` reads it back. The
    facts of an older driver name no slot, and then nothing is said."""
    tagged = _tags(tree, "v4.23.0")
    _commit(tree, {".changes/feat-x.yaml": "bump: minor\nsummary: a change\n"})
    extra = {} if slot is None else {"slot": slot}
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": [], **extra})
    assert code == 0, answer
    lines = [x for x in answer["message"].splitlines() if x.startswith("landed:")]
    assert lines == ([] if said is None else [said])


def test_a_slot_that_is_no_list_of_prs_refuses(tmp_path: Path, tree: Path) -> None:
    code, answer = _run(tmp_path, tree, {"tags": _tags(tree, "v4.23.0"), "waiting": [],
                                         "slot": ["12"]})  # fmt: skip
    assert code == 1 and "`slot`" in answer["error"]


def test_a_pr_merged_before_fr_existed_has_no_fragment(tmp_path: Path, tree: Path) -> None:
    tagged = _tags(tree, "v4.23.0")
    (fr_sha,) = _fr(tree, "minor s")
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": [], "fr_sha": fr_sha,
                                         "prs": [_placed(frCommit=None)]})  # fmt: skip
    assert code == 0 and answer["release"] == "none", answer


def test_a_fragment_left_out_is_named_and_the_release_goes_on(tmp_path: Path, tree: Path) -> None:
    """R3: the fragment did not change after the previous merge from the head."""
    tagged = _tags(tree, "v4.23.0")
    (fr_sha,) = _fr(tree, "minor the last PR's")
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": [], "fr_sha": fr_sha,
                                         "prs": [_placed(frCommit=fr_sha,
                                                         frPrevious=fr_sha)]})  # fmt: skip
    assert code == 0 and answer["release"] == "none", answer
    (note,) = answer["notes"]
    assert note == "left out: #9 (feat/new), whose fragment is the earlier PR's from that head"
    assert answer["why"] == "no pending fragment, and the newest tag is a final"


@pytest.mark.parametrize(
    ("change", "said"),
    [("minor caf\udce9", "is not UTF-8"), ("huge s", "bump: 'huge' is not one of"),
     ("minor s\nmore: x", "more: unknown key")],
    ids=["bytes", "value", "key"],
)  # fmt: skip
def test_a_fragment_that_is_none_is_refused_naming_pr_commit_and_path(
    tmp_path: Path, tree: Path, change: str, said: str
) -> None:
    """Lens l-errors-r5: an answer the driver can show, never a traceback."""
    tagged = _tags(tree, "v4.23.0")
    (fr_sha,) = _fr(tree, change)
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": [], "fr_sha": fr_sha,
                                         "prs": [_placed(frCommit=fr_sha)]})  # fmt: skip
    assert code == 1
    for part in ("#9 (feat/new)", f"{fr_sha[:12]}:{NEW}/change.yaml", said):
        assert part in answer["error"]


def test_facts_that_place_no_merge_are_read_at_fr_sha_and_name_the_upgrade(
    tmp_path: Path, tree: Path
) -> None:
    """A driver one release behind sends no frCommit: the program reads at fr_sha."""
    tagged = _tags(tree, "v4.23.0")
    _first, edited = _fr(tree, "minor first", "major edited")
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": [], "fr_sha": edited,
                                         "prs": [_placed()], "earlier": {}})  # fmt: skip
    assert code == 0, answer
    assert (answer["release"], answer["version"]) == ("final", "5.0.0")
    (note,) = answer["notes"]
    assert "install fr from main on the driver's host" in note and note not in answer["why"]


def test_no_final_tag_refuses_rather_than_reading_the_version_files(
    tmp_path: Path, tree: Path
) -> None:
    _commit(tree, {".changes/feat-x.yaml": "bump: minor\nsummary: a change\n"})
    code, answer = _run(tmp_path, tree, {"tags": {}, "waiting": []})
    assert code == 1 and "no final tag" in answer["error"]


def test_facts_of_another_schema_refuse(tmp_path: Path, tree: Path) -> None:
    code, answer = _run(tmp_path, tree, {"schema": 2, "tags": {}, "waiting": []})
    assert code == 1 and "schema 1" in answer["error"]


def test_the_program_runs_with_no_credential_and_no_forge(
    tmp_path: Path, tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tagged = _tags(tree, "v4.23.0")
    _commit(tree, {".changes/feat-x.yaml": "bump: patch\nsummary: a change\n"})
    monkeypatch.setenv("GH_TOKEN", "secret")
    code, answer = _run(tmp_path, tree, {"tags": tagged, "waiting": []})
    assert code == 0 and answer["release"] == "final"


# -- the queue's settings (R35a, R56) ---------------------------------------------


def _block(**kw: Any) -> QueueBlock:
    return QueueBlock.model_validate({"ci": "push", **kw})


PROG = ["python3", "scripts/release_program.py"]


def test_queue_accepts_release_train_with_a_program() -> None:
    block = _block(release="train", release_program=PROG)
    assert block.release == "train" and block.release_program == PROG
    assert block.release_owed_hours >= 1
    config = queue_config(block)
    assert config.release == "train" and config.release_program == tuple(PROG)
    assert queue_refusal(block, ci_none=False) is None


def test_train_without_a_program_or_with_land_merge_is_refused() -> None:
    assert "release_program" in (queue_refusal(_block(release="train"), ci_none=False) or "")
    merge = _block(release="train", release_program=PROG, land="merge")
    assert "land: push" in (queue_refusal(merge, ci_none=False) or "")


def test_train_with_a_version_block_is_refused() -> None:
    block = _block(release="train", release_program=PROG)
    assert "version:" in (queue_refusal(block, ci_none=False, versioned=True) or "")


def test_a_program_is_an_argument_list_never_a_string() -> None:
    with pytest.raises(ValidationError):
        _block(release="train", release_program="python3 scripts/release_program.py")
    with pytest.raises(ValidationError):
        _block(release="train", release_program=[])


def test_the_retired_workflow_keys_are_read_and_ignored() -> None:
    block = _block(release="none", release_workflow="release.yml", release_wait_hours=2)
    assert "release_workflow" not in block.model_dump()


# ------------------------------------------------ an asked number (gates-and-queue R52)


def test_an_asked_version_is_made_with_that_number(tmp_path: Path, tree: Path) -> None:
    code, answer = _run(tmp_path, tree, {"tags": _tags(tree, "v4.23.0"), "waiting": [],
                                         "version": "5.0.0"})  # fmt: skip
    assert code == 0, answer
    assert (answer["release"], answer["version"]) == ("final", "5.0.0")
    assert "fr-commit: none" in answer["message"]


@pytest.mark.parametrize(
    ("version", "waiting", "why"),
    [
        ("4.23.0", [], "exists already"),  # a tag is never made twice
        ("4.22.0", [], "not above"),  # nor a number below the last final
        ("5.0.0", WAITS, "still wait"),  # an asked final still needs no holding gate waiting
        ("5.0.0", None, "cannot be read"),
        ("five", [], "not a version"),
    ],
)
def test_an_asked_version_that_cannot_be_released_refuses(
    tmp_path: Path, tree: Path, version: str, waiting: Any, why: str
) -> None:
    code, answer = _run(tmp_path, tree, {"tags": _tags(tree, "v4.23.0"), "waiting": waiting,
                                         "version": version})  # fmt: skip
    assert code == 1 and why in answer["error"]


def test_an_asked_candidate_is_made_while_a_gate_waits(tmp_path: Path, tree: Path) -> None:
    code, answer = _run(tmp_path, tree, {"tags": _tags(tree, "v4.23.0"), "waiting": WAITS,
                                         "version": "5.0.0-rc.1"})  # fmt: skip
    assert code == 0 and (answer["release"], answer["version"]) == ("rc", "5.0.0-rc.1")
