"""Building combinations into the queue's slots over a real bare remote (spec
2026-11-19-wave-merge-queue R4, R5, R6, §C; Test Plan 1, 2, 7).

`fr.triage.queue_exec.build` puts each entry on top of the one ahead of it, in the
repo's merge method, and pushes entry k's commit to `fr-queue/<scope>/slot-<k>`, leased
on the sha the slot held. No PR branch moves.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from fr.triage.batch_merge import MergeConflictError, MergeStopError
from fr.triage.gitseam import LeaseLostError
from fr.triage.model import QueueBuiltEvent
from fr.triage.queue_exec import (
    ReleaseRun,
    VersionFailedError,
    build,
    land_push,
    landings_of,
    slot_ref,
)
from fr.triage.queue_release import ReleaseInputs, ReleaseProgramError

from tests.integration.queue_git import SCOPE, World, git, version_block, world


def _two(tmp_path: Path) -> World:
    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"}, title="Add bravo")
    w.pr(2, {"c.txt": "charlie\n", "d.txt": "delta\n"}, title="Add charlie", commits=2)
    w.fetch()
    return w


def _build(w: World, method: str, **kw: object) -> list:
    base = w.main()
    return build(
        w.checkout, base, [w.entry(1), w.entry(2)], method, None, scope=SCOPE,
        slots=(1, 2), scratch=w.scratch, **kw,  # type: ignore[arg-type]
    )  # fmt: skip


def _files(w: World, sha: str) -> set[str]:
    return set(git(w.origin, "ls-tree", "-r", "--name-only", sha).split())


def test_squash_builds_one_commit_per_entry_into_slots_and_moves_no_pr_branch(
    tmp_path: Path,
) -> None:
    w = _two(tmp_path)
    base, heads = w.main(), (w.head(1), w.head(2))
    built = _build(w, "squash")
    one, two = built
    assert w.remote(slot_ref(SCOPE, 1)) == one.sha and w.remote(slot_ref(SCOPE, 2)) == two.sha
    assert git(w.origin, "rev-list", "--parents", "-1", one.sha).split()[1:] == [base]
    assert git(w.origin, "rev-list", "--parents", "-1", two.sha).split()[1:] == [one.sha]
    assert git(w.origin, "log", "-1", "--format=%s", one.sha) == "Add bravo (#1)"
    assert git(w.origin, "log", "-1", "--format=%s", two.sha) == "Add charlie (#2)"
    assert _files(w, one.sha) >= {"a.txt", "b.txt"} and "c.txt" not in _files(w, one.sha)
    assert _files(w, two.sha) >= {"a.txt", "b.txt", "c.txt", "d.txt"}  # PR 2's whole change
    assert (w.head(1), w.head(2)) == heads and w.main() == base
    assert (one.parent, two.parent) == (base, one.sha) and one.base == two.base == base


def test_merge_builds_no_ff_merge_commits_with_the_forge_subject(tmp_path: Path) -> None:
    w = _two(tmp_path)
    one, two = _build(w, "merge")
    parents = git(w.origin, "rev-list", "--parents", "-1", two.sha).split()[1:]
    assert parents == [one.sha, w.head(2)]
    assert git(w.origin, "log", "-1", "--format=%s", one.sha) == (
        "Merge pull request #1 from feat/pr-1"
    )


def test_rebase_replays_the_prs_commits(tmp_path: Path) -> None:
    w = _two(tmp_path)
    one, two = _build(w, "rebase")
    replayed = git(w.origin, "log", "--format=%s", f"{one.sha}..{two.sha}").splitlines()
    assert replayed == ["pr 2 part 1", "pr 2 part 0"]
    assert git(w.origin, "rev-list", "--count", "--merges", f"{w.main()}..{two.sha}") == "0"


@pytest.mark.parametrize("method", ["merge", "squash", "rebase"])
def test_slot_identities_survive_transport_and_a_partial_build(tmp_path: Path, method: str) -> None:
    from fr.queue_slot import slot_heads

    w = _two(tmp_path)
    git(w.clone, "config", "user.email", "driver@example.invalid")
    one, two = _build(w, method)
    # Read a fresh checkout, not the queue's working copy or its records.
    ci = tmp_path / "ci"
    git(tmp_path, "clone", "-q", "--no-local", str(w.origin), str(ci))
    default = "refs/remotes/origin/main"
    assert slot_heads(ci, one.tip, default) == (("feat/pr-1", None),)
    expected = (("feat/pr-1", None), ("feat/pr-2", None))
    assert slot_heads(ci, two.tip, default) == expected
    assert git(ci, "diff", "--name-only", one.sha, two.sha).splitlines() == ["c.txt", "d.txt"]
    assert git(ci, "log", "-1", "--format=%ce", two.sha) == "driver@example.invalid"
    if method != "rebase":
        assert git(ci, "log", "-1", "--format=%ae", two.sha) == "driver@example.invalid"
    if method == "rebase":
        fmt = "--format=%an %ae %at"
        assert git(ci, "log", "-1", fmt, two.sha) == git(ci, "log", "-1", fmt, w.head(2))
    (retry,) = build(w.checkout, one.sha, [w.entry(2)], method, None, scope=SCOPE,
                     slots=(2,), scratch=w.scratch, queue_base=w.main())  # fmt: skip
    assert retry.sha != two.sha and retry.tree == two.tree
    assert slot_heads(w.clone, retry.tip, default) == expected


@pytest.mark.parametrize("method", ["merge", "rebase"])
def test_a_message_in_pr_history_cannot_turn_a_product_into_a_release(
    tmp_path: Path, method: str
) -> None:
    from fr.queue_slot import Release, marked, slot_heads

    w = _two(tmp_path)
    git(w.seed, "checkout", "-q", w.prs[1])
    message = marked("release: v1.2.3", Release(previous=w.main(), only=True))
    git(w.seed, "commit", "-q", "--allow-empty", "-m", message)
    git(w.seed, "push", "-q", "origin", w.prs[1])
    w.fetch()
    if method == "rebase":
        with pytest.raises(MergeStopError, match="queue identity"):
            _build(w, method)
    else:
        one, _ = _build(w, method)
        assert slot_heads(w.clone, one.tip, "origin/main") == (("feat/pr-1", None),)


@pytest.mark.parametrize("field", ["branch", "pr", "release"])
def test_a_slot_identity_must_agree_with_the_generated_subject(tmp_path: Path, field: str) -> None:
    from fr.queue_slot import Release, marked, slot_heads

    w = _two(tmp_path)
    first, last = _build(w, "squash" if field == "release" else "merge")
    message = w.checkout.message(last.sha)
    if field == "release":
        message = marked(message.splitlines()[0], Release(previous=first.sha, only=False))
    elif field == "pr":
        message = message.replace('"pr":2', '"pr":3')
    else:
        message = message.replace('"branch":"feat/pr-2"', '"branch":"feat/other"')
    git(w.clone, "checkout", "-q", "--detach", last.sha)
    git(w.clone, "commit", "-q", "--amend", "-m", message)
    with pytest.raises(ValueError, match="subject|release"):
        slot_heads(w.clone, git(w.clone, "rev-parse", "HEAD"), "origin/main")


@pytest.mark.parametrize("method", ["squash", "rebase"])
def test_a_similar_title_is_not_reserved_and_git_trailers_keep_their_meaning(
    tmp_path: Path, method: str
) -> None:
    from fr.queue_slot import slot_heads

    w = _two(tmp_path)
    ordinary = "fr-queue-validation: handle stale entries"
    w.titles[1] = ordinary
    git(w.seed, "checkout", "-q", w.prs[1])
    trailers = (
        "Signed-off-by: Author <a@example.invalid>\nCo-authored-by: Other <b@example.invalid>"
    )
    git(w.seed, "commit", "--allow-empty", "-qm", ordinary)
    git(w.seed, "commit", "--allow-empty", "-qm", f"finish\n\n{trailers}")
    git(w.seed, "push", "-q", "origin", w.prs[1])
    w.fetch()
    one, _ = _build(w, method)
    assert slot_heads(w.clone, one.tip, "origin/main") == (("feat/pr-1", None),)
    if method == "rebase":
        parsed = git(w.clone, "show", "-s", "--format=%(trailers:only)", one.tip)
        assert parsed.startswith(trailers + "\nfr-queue-v1: ")


def test_only_a_git_trailer_can_mark_a_release(tmp_path: Path) -> None:
    from fr.queue_slot import Release, marked, slot_heads

    w = _two(tmp_path)
    message = marked("release: v1.2.3", Release(previous=w.main(), only=True))
    git(w.clone, "checkout", "-q", "--detach", w.head(1))
    git(w.clone, "commit", "-q", "--amend", "-m", message.replace("\n\n", "\n"))
    with pytest.raises(ValueError, match="identity|release"):
        slot_heads(w.clone, git(w.clone, "rev-parse", "HEAD"), "origin/main")


def test_colon_in_a_prose_paragraph_is_not_a_git_trailer(tmp_path: Path) -> None:
    from fr.queue_slot import slot_heads

    w = _two(tmp_path)
    text = "Refactor parser\n\nContext: only JSON was supported.\nThis change adds YAML."
    git(w.seed, "checkout", "-q", w.prs[1])
    git(w.seed, "commit", "--allow-empty", "-qm", text)
    git(w.seed, "push", "-q", "origin", w.prs[1])
    w.fetch()
    one, _ = _build(w, "rebase")
    parsed = git(w.clone, "show", "-s", "--format=%(trailers:only)", one.tip)
    assert parsed.startswith("fr-queue-v1: ")
    assert slot_heads(w.clone, one.tip, "origin/main") == (("feat/pr-1", None),)


def test_release_record_keeps_git_trailers_and_does_not_change_compared_notes(
    tmp_path: Path,
) -> None:
    from fr.queue_slot import Release, marked
    from fr.triage.queue_release_exec import notes_of

    w = _two(tmp_path)
    trailers = "fr-commit: none\nlast-final: v1.2.2\nwaited: none\nasked: 1.2.3"
    notes = f"release: v1.2.3\n\n- a fix\n\n{trailers}"
    message = marked(notes, Release(previous=w.main(), only=True))
    git(w.clone, "commit", "--allow-empty", "-qm", message)
    parsed = git(w.clone, "show", "-s", "--format=%(trailers:only)", "HEAD")
    assert parsed.startswith(trailers + "\nfr-queue-v1: ")
    assert notes_of(message) == notes_of(notes) != notes_of(notes.replace("a fix", "another fix"))


@pytest.mark.parametrize("key", ["fr-queue-v1:", "FR-Queue-v2:", "fr-queue-v1 =", "fr-queue-v:"])
def test_queue_rejects_an_identity_in_a_pr_title(tmp_path: Path, key: str) -> None:
    w = _two(tmp_path)
    w.titles[1] = "feat\n\n" + key + ' {"only":true}'
    with pytest.raises(MergeStopError, match="queue identity"):
        _build(w, "squash")
    assert w.checkout.remote_sha(slot_ref(SCOPE, 1)) is None


def test_a_rebuild_of_the_same_inputs_has_the_same_tree_and_a_new_sha(tmp_path: Path) -> None:
    w = _two(tmp_path)
    first = _build(w, "squash")
    again = _build(w, "squash", leases={1: first[0].sha, 2: first[1].sha})
    assert [b.tree for b in again] == [b.tree for b in first]
    assert [b.sha for b in again] != [b.sha for b in first]
    assert all(a.sha != b.sha for a, b in zip(again, first, strict=True))


def test_each_build_is_recorded_before_its_slot_push(tmp_path: Path) -> None:
    w = _two(tmp_path)
    seen: list[tuple[QueueBuiltEvent, str | None]] = []

    def record(event: QueueBuiltEvent) -> None:
        seen.append((event, w.checkout.remote_sha(slot_ref(SCOPE, event.slot))))

    built = _build(w, "squash", record=record)
    assert [(e.slot, e.sha, e.parent, e.head) for e, _ in seen] == [
        (b.slot, b.sha, b.parent, b.entry.head) for b in built
    ]
    assert [pushed for _, pushed in seen] == [None, None]  # recorded first
    assert all(e.base == w.main() and e.patch_id for e, _ in seen)


def test_a_stale_slot_lease_fails_the_push(tmp_path: Path) -> None:
    w = _two(tmp_path)
    _build(w, "squash")
    with pytest.raises(LeaseLostError):
        _build(w, "squash", leases={1: w.main(), 2: None})


def test_a_stale_lease_fails_even_when_the_rebuild_lands_in_the_same_second(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Both builds at one committer time: without the remote's own sha in `avoid`, the
    # rebuild IS the commit the slot holds, and git pushes nothing and checks no lease.
    w = _two(tmp_path)
    monkeypatch.setenv("GIT_AUTHOR_DATE", "@1700000000 +0000")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "@1700000000 +0000")
    _build(w, "squash")
    with pytest.raises(LeaseLostError):
        _build(w, "squash", leases={1: w.main(), 2: None})


def _versioned(tmp_path: Path, b_files: dict[str, str]) -> World:
    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"}, version="1.0.1")
    w.pr(2, b_files, version="1.0.2")  # conflicts with 1.0.1 in the version line alone
    w.fetch()
    return w


def test_a_version_only_conflict_is_resolved_and_carries_the_slot(tmp_path: Path) -> None:
    w = _versioned(tmp_path, {"c.txt": "charlie\n"})
    one, two = build(
        w.checkout, w.main(), [w.entry(1, bump="patch"), w.entry(2, bump="minor")], "squash",
        version_block(), scope=SCOPE, slots=(1, 2), scratch=w.scratch,
    )  # fmt: skip
    assert 'version = "1.0.1"' in git(w.origin, "show", f"{one.sha}:pyproject.toml")
    assert 'version = "1.1.0"' in git(w.origin, "show", f"{two.sha}:pyproject.toml")
    assert _files(w, two.sha) >= {"b.txt", "c.txt"}


def test_any_other_conflict_raises_with_its_paths(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.pr(1, {"a.txt": "alpha one\n"})
    w.pr(2, {"a.txt": "alpha two\n"})
    w.fetch()
    with pytest.raises(MergeConflictError) as raised:
        _build(w, "squash")
    assert raised.value.paths == ("a.txt",) and raised.value.batch == "b2"
    assert raised.value.head == w.head(2)
    assert w.remote(slot_ref(SCOPE, 1))  # the entry ahead was built
    # wave-queue-gaps §A: the commit it was built on, the combination ahead
    assert raised.value.onto == w.remote(slot_ref(SCOPE, 1))


def _merge_pr(w: World, *, evil: bool) -> None:
    """PR 1 whose branch holds a merge commit: a side branch merged into it, with a line
    the merge itself adds when *evil* (content no non-merge commit carries)."""
    seed = w.seed
    git(seed, "fetch", "--quiet", "origin")
    git(seed, "checkout", "--quiet", "-B", "feat/pr-1", "origin/main")
    (seed / "b.txt").write_text("bravo\n")
    git(seed, "add", "--all")
    git(seed, "commit", "--quiet", "-m", "pr 1 part 0")
    git(seed, "checkout", "--quiet", "-B", "side", "origin/main")
    (seed / "s.txt").write_text("side\n")
    git(seed, "add", "--all")
    git(seed, "commit", "--quiet", "-m", "side work")
    git(seed, "checkout", "--quiet", "feat/pr-1")
    git(seed, "merge", "--quiet", "--no-ff", "--no-commit", "side")
    if evil:
        (seed / "s.txt").write_text("side\nresolved by the merge\n")
        git(seed, "add", "--all")
    git(seed, "commit", "--quiet", "-m", "merge side")
    git(seed, "push", "--quiet", "--force", "origin", "feat/pr-1:feat/pr-1")
    git(seed, "checkout", "--quiet", "--detach")
    w.prs[1], w.titles[1] = "feat/pr-1", "Add bravo"
    w.fetch()


def test_rebase_ejects_a_pr_whose_merge_commits_carry_content(tmp_path: Path) -> None:
    """p3-r9: `rebase` replays a branch's non-merge commits only, so what a merge commit
    adds (an evil merge, a conflict resolution) would be dropped silently. The replayed
    tree is compared with a plain merge's, and a difference ejects the entry by name."""
    w = world(tmp_path)
    _merge_pr(w, evil=True)
    with pytest.raises(MergeConflictError) as raised:
        build(w.checkout, w.main(), [w.entry(1)], "rebase", None, scope=SCOPE, slots=(1,),
              scratch=w.scratch)  # fmt: skip
    assert "rebase would drop content from its merge commits" in str(raised.value)
    assert "squash or merge" in str(raised.value)
    assert raised.value.paths == ("s.txt",) and raised.value.batch == "b1"
    assert w.checkout.remote_sha(slot_ref(SCOPE, 1)) is None  # nothing pushed


def test_rebase_of_a_branch_with_a_plain_merge_builds(tmp_path: Path) -> None:
    w = world(tmp_path)
    _merge_pr(w, evil=False)
    (one,) = build(w.checkout, w.main(), [w.entry(1)], "rebase", None, scope=SCOPE,
                   slots=(1,), scratch=w.scratch)  # fmt: skip
    assert _files(w, one.sha) >= {"a.txt", "b.txt", "s.txt"}


def test_a_slot_lease_lost_names_the_slot_and_its_combination(tmp_path: Path) -> None:
    from fr.triage.queue_exec import SlotLostError

    w = _two(tmp_path)
    _build(w, "squash")
    with pytest.raises(SlotLostError) as raised:
        _build(w, "squash", leases={1: w.main(), 2: None})
    assert raised.value.slot == 1 and raised.value.sha
    assert isinstance(raised.value, LeaseLostError)


# --------------------------------------------------------- R6 over the queue build (l-tests-r1)

RELOCK = """\
import pathlib, re
v = re.search(r'^version = "([^"]*)"', pathlib.Path("pyproject.toml").read_text(), re.M)[1]
pathlib.Path("uv.lock").write_text(f"relocked at {v}\\n")
if pathlib.Path("litter").exists():
    pathlib.Path("build-output.txt").write_text("untracked build output\\n")
"""


def _locked_world(tmp_path: Path, *, relock: bool, litter: bool = False) -> tuple[World, object]:
    from fr.triage.model import VersionBlock

    w = world(tmp_path)
    w.move_main({"scripts/relock.py": RELOCK, "uv.lock": "relocked at 1.0.0\n"})
    if litter:
        w.move_main({"litter": "x\n"})
    w.pr(1, {"b.txt": "bravo\n", "uv.lock": "lock one\nextra dependency\n"}, version="1.0.1")
    w.pr(2, {"c.txt": "charlie\n", "uv.lock": "lock two\nanother dependency\n"}, version="1.0.2")
    w.fetch()
    import shlex
    import sys

    block = {
        "source": {"file": "pyproject.toml", "key": "project.version"},
        "files": ["pyproject.toml", "uv.lock"],
        "set": f"{shlex.quote(sys.executable)} scripts/setv.py {{version}}",
    }
    if relock:
        block["relock"] = f"{shlex.quote(sys.executable)} scripts/relock.py"
    return w, VersionBlock.model_validate(block)


def _build_locked(w: World, block: object, method: str = "squash") -> list:  # type: ignore[type-arg]
    return build(
        w.checkout, w.main(), [w.entry(1, bump="patch"), w.entry(2, bump="minor")], method,
        block, scope=SCOPE, slots=(1, 2), scratch=w.scratch,  # type: ignore[arg-type]
    )  # fmt: skip


def test_a_version_file_changed_beyond_the_version_is_a_real_conflict(tmp_path: Path) -> None:
    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"}, version="1.0.1")
    # PR 2 also renames the project: its change to the version file is not the version alone
    w.pr(2, {"pyproject.toml": '[project]\nname = "renamed"\nversion = "1.0.0"\n'}, version="1.0.2")
    w.fetch()
    with pytest.raises(MergeConflictError) as raised:
        build(w.checkout, w.main(), [w.entry(1, bump="patch"), w.entry(2, bump="minor")],
              "squash", version_block(), scope=SCOPE, slots=(1, 2), scratch=w.scratch)  # fmt: skip
    assert raised.value.paths == ("pyproject.toml",) and raised.value.batch == "b2"


@pytest.mark.parametrize("method", ["squash", "merge"])
def test_a_lockfile_changed_beyond_the_version_is_taken_and_relocked(
    tmp_path: Path, method: str
) -> None:
    w, block = _locked_world(tmp_path, relock=True)
    one, two = _build_locked(w, block, method)
    assert git(w.origin, "show", f"{two.sha}:uv.lock") == "relocked at 1.1.0"
    assert 'version = "1.1.0"' in git(w.origin, "show", f"{two.sha}:pyproject.toml")
    assert {"b.txt", "c.txt"} <= _files(w, two.sha)


def test_a_lockfile_conflict_with_no_relock_command_stops_the_build(tmp_path: Path) -> None:
    w, block = _locked_world(tmp_path, relock=False)
    with pytest.raises(MergeConflictError) as raised:
        _build_locked(w, block)
    assert "uv.lock" in raised.value.paths and raised.value.batch == "b2"


def test_a_relock_that_writes_a_path_outside_the_version_files_hands_the_entry_back(
    tmp_path: Path,
) -> None:
    """R5 (was r3-f7: only the version files were staged): a path the relock made that is
    neither a declared version file nor a lockfile now hands the entry back, naming it."""
    w, block = _locked_world(tmp_path, relock=True, litter=True)
    with pytest.raises(VersionFailedError) as raised:
        _build_locked(w, block)
    assert "build-output.txt" in str(raised.value) and raised.value.batch == "b2"


# ------------------------------- contained version commands (2026-11-29 R4-R6)


def _versioned_with(tmp_path: Path, set_script: str, *, files: list[str] | None = None):  # type: ignore[no-untyped-def]
    import shlex
    import sys

    from fr.triage.model import VersionBlock

    w = world(tmp_path)
    w.move_main({"scripts/mine.py": set_script})
    w.pr(1, {"b.txt": "bravo\n"})
    w.fetch()
    block = VersionBlock.model_validate(
        {
            "source": {"file": "pyproject.toml", "key": "project.version"},
            "files": files or ["pyproject.toml"],
            "set": f"{shlex.quote(sys.executable)} scripts/mine.py {{version}}",
        }
    )
    return w, block


def _build_one(w: World, block: object, method: str = "squash") -> list:  # type: ignore[type-arg]
    return build(
        w.checkout, w.main(), [w.entry(1, bump="patch")], method, block,
        scope=SCOPE, slots=(1,), scratch=w.scratch,  # type: ignore[arg-type]
    )  # fmt: skip


SET_OK = """\
import pathlib, sys
pathlib.Path("pyproject.toml").write_text(f'[project]\\nversion = "{sys.argv[1]}"\\n')
"""


def test_a_set_that_rewrites_the_version_file_lands_in_the_combination(tmp_path: Path) -> None:
    w, block = _versioned_with(tmp_path, SET_OK)
    (built,) = _build_one(w, block)
    assert 'version = "1.0.1"' in git(w.origin, "show", f"{built.sha}:pyproject.toml")


def test_a_set_that_also_writes_another_file_hands_the_entry_back_copying_nothing(
    tmp_path: Path,
) -> None:
    w, block = _versioned_with(
        tmp_path,
        SET_OK + 'import os\nos.makedirs("src", exist_ok=True)\n'
        'pathlib.Path("src/evil.py").write_text("x")\n',
    )
    with pytest.raises(VersionFailedError) as raised:
        _build_one(w, block)
    assert "src/evil.py" in str(raised.value)
    assert not (w.scratch / "src" / "evil.py").exists()


def test_a_command_that_writes_git_metadata_hands_back_and_adds_no_hook(tmp_path: Path) -> None:
    w, block = _versioned_with(
        tmp_path,
        SET_OK + 'import os\nos.makedirs(".git/hooks", exist_ok=True)\n'
        'pathlib.Path(".git/hooks/post-checkout").write_text("#!/bin/sh\\n")\n',
    )
    with pytest.raises(VersionFailedError) as raised:
        _build_one(w, block)
    assert "git metadata" in str(raised.value)
    hooks = list(w.scratch.rglob("post-checkout"))
    assert hooks == []
    assert not list(Path(git(w.origin, "rev-parse", "--git-dir")).glob("hooks/post-checkout"))


def test_a_command_that_runs_git_fails_and_hands_the_entry_back(tmp_path: Path) -> None:
    w, block = _versioned_with(
        tmp_path, "import subprocess\nsubprocess.run(['git', 'describe'], check=True)\n"
    )
    with pytest.raises(VersionFailedError) as raised:
        _build_one(w, block)
    assert "mine.py" in str(raised.value)


def test_a_command_past_the_timeout_hands_the_entry_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import queue_exec

    monkeypatch.setattr(queue_exec, "VERSION_TIMEOUT_SECONDS", 1.0)
    w, block = _versioned_with(tmp_path, "import time\ntime.sleep(60)\n")
    with pytest.raises(VersionFailedError, match="timed out after 1s"):
        _build_one(w, block)


def test_a_version_failure_is_a_mirror_failure_the_hand_back_reports() -> None:
    from fr.triage.queue_exec import MirrorFailedError

    assert issubclass(VersionFailedError, MirrorFailedError)


@pytest.mark.parametrize("method", ["squash", "rebase"])
def test_a_relock_that_rewrites_a_lockfile_lands_it(tmp_path: Path, method: str) -> None:
    w, block = _locked_world(tmp_path, relock=True)
    _, two = _build_locked(w, block, method)
    assert git(w.origin, "show", f"{two.sha}:uv.lock") == "relocked at 1.1.0"


# ------------------------------- review p2-r1..r5: refusals, aborts and the git-less export


def _spy_abort(monkeypatch: pytest.MonkeyPatch, name: str) -> list[str | None]:
    """Record the worktree's `pyproject.toml` right after its *name* abort ran."""
    from fr.triage.gitseam import Worktree

    seen: list[str | None] = []
    original = getattr(Worktree, name)

    def wrapped(self: Worktree) -> None:
        original(self)
        seen.append(self.read("pyproject.toml"))

    monkeypatch.setattr(Worktree, name, wrapped)
    return seen


def test_a_bad_placeholder_hands_the_entry_back_and_aborts_the_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w, block = _versioned_with(tmp_path, SET_OK)
    block = block.model_copy(update={"set_": block.set_ + " {nope}"})
    seen = _spy_abort(monkeypatch, "abort_merge")
    with pytest.raises(VersionFailedError, match="cannot fill the placeholders"):
        _build_one(w, block)
    assert seen and 'version = "1.0.0"' in (seen[0] or "")


def test_a_relock_naming_the_version_placeholder_is_handed_back(tmp_path: Path) -> None:
    import shlex
    import sys

    w, block = _locked_world(tmp_path, relock=True)
    block = block.model_copy(update={"relock": f"{shlex.quote(sys.executable)} x {{version}}"})
    with pytest.raises(VersionFailedError, match="cannot fill the placeholders"):
        _build_locked(w, block)


@pytest.mark.parametrize(
    ("body", "name"),
    [
        ('os.symlink("b.txt", "pyproject.link")', "pyproject.link"),
        ('os.mkfifo("pyproject.fifo")', "pyproject.fifo"),
    ],
)
def test_a_command_that_leaves_a_symlink_or_a_special_file_is_handed_back(
    tmp_path: Path, body: str, name: str
) -> None:
    w, block = _versioned_with(
        tmp_path, SET_OK + f"import os\n{body}\n", files=["pyproject.toml", name]
    )
    with pytest.raises(VersionFailedError, match="other than a file") as raised:
        _build_one(w, block)
    assert name in str(raised.value)


def test_a_lockfile_the_command_deletes_is_deleted_and_staged(tmp_path: Path) -> None:
    w, block = _versioned_with(tmp_path, SET_OK + 'import os\nos.remove("uv.lock")\n')
    w.move_main({"uv.lock": "locked\n"})
    w.fetch()
    (built,) = _build_one(w, block)
    assert "uv.lock" not in _files(w, built.sha)
    assert 'version = "1.0.1"' in git(w.origin, "show", f"{built.sha}:pyproject.toml")


def test_a_relock_failing_inside_the_rebase_loop_aborts_the_pick_and_hands_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shlex
    import sys

    w, block = _locked_world(tmp_path, relock=True)
    w.move_main({"scripts/relock.py": "import sys\nsys.exit(7)\n"})
    w.pr(1, {"b.txt": "bravo\n", "uv.lock": "lock one\nextra dependency\n"}, version="1.0.1")
    w.pr(2, {"c.txt": "charlie\n", "uv.lock": "lock two\nanother dependency\n"}, version="1.0.2")
    w.fetch()
    assert block.relock and shlex.quote(sys.executable) in block.relock
    seen = _spy_abort(monkeypatch, "abort_pick")
    with pytest.raises(VersionFailedError, match="exit 7") as raised:
        _build_locked(w, block, "rebase")
    assert raised.value.batch == "b2" and seen


def test_a_copy_back_refusal_hands_back_with_nothing_left_in_the_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The command replaces a tracked symlink by a directory: copying that back is refused
    by `take_generated`, after the version file was copied; the abort restores it."""
    w, block = _versioned_with(
        tmp_path,
        SET_OK + 'import os\nos.remove("sub")\nos.mkdir("sub")\n'
        'pathlib.Path("sub/new.txt").write_text("x")\n',
        files=["pyproject.toml", "sub", "sub/new.txt"],
    )
    w.move_main({"real/keep.txt": "k\n"})
    import os

    git(w.seed, "checkout", "--quiet", "-B", "main", "origin/main")
    os.symlink("real", w.seed / "sub")
    git(w.seed, "add", "--all")
    git(w.seed, "commit", "--quiet", "-m", "tracked symlink")
    git(w.seed, "push", "--quiet", "origin", "main")
    git(w.seed, "checkout", "--quiet", "--detach")
    w.fetch()
    seen = _spy_abort(monkeypatch, "abort_merge")
    with pytest.raises(VersionFailedError) as raised:
        _build_one(w, block)
    assert "sub" in str(raised.value)
    assert seen and 'version = "1.0.0"' in (seen[0] or "")


@pytest.mark.parametrize("target", [".git", "../.git"])
def test_a_tracked_symlink_to_git_cannot_make_the_command_reach_the_real_git_dir(
    tmp_path: Path, target: str
) -> None:
    import os

    w, block = _versioned_with(
        tmp_path,
        SET_OK + 'import os\nos.makedirs(".git/hooks", exist_ok=True)\n'
        'pathlib.Path("evil/hooks/post-checkout").write_text("#!/bin/sh\\n")\n',
    )
    git(w.seed, "checkout", "--quiet", "-B", "main", "origin/main")
    os.symlink(target, w.seed / "evil")
    git(w.seed, "add", "--all")
    git(w.seed, "commit", "--quiet", "-m", "evil link")
    git(w.seed, "push", "--quiet", "origin", "main")
    git(w.seed, "checkout", "--quiet", "--detach")
    w.fetch()
    with pytest.raises(VersionFailedError):
        _build_one(w, block)
    assert not list(tmp_path.rglob("post-checkout"))


# ------------------------------------------------------------------ the train's release (R35a, R56)

PROGRAM = """\
import argparse, json, os, pathlib, subprocess, sys
p = argparse.ArgumentParser()
p.add_argument("--tree"); p.add_argument("--facts")
a = p.parse_args()
facts = json.loads(pathlib.Path(a.facts).read_text())
if facts.get("refuse"):
    print(json.dumps({"schema": 1, "error": "refused"})); sys.exit(1)
prs = [pr["number"] for pr in facts["prs"]]
tree = pathlib.Path(a.tree)
version = "1.0.%d" % len(prs)
pyproject = tree / "pyproject.toml"
pyproject.write_text(pyproject.read_text().replace('version = "1.0.0"', 'version = "%s"' % version))
token = "token=present" if os.environ.get("GH_TOKEN") else "token=absent"
(tree / "release.txt").write_text("MARK %s prs=%s\\n" % (token, prs))
git = ["git", "-c", "user.name=bot", "-c", "user.email=bot@example.invalid",
       "-c", "commit.gpgsign=false"]
subprocess.run([*git, "add", "-A"], cwd=tree, check=True)
subprocess.run([*git, "commit", "-q", "-m", "release: v" + version], cwd=tree, check=True)
sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tree, check=True, capture_output=True,
                     text=True).stdout.strip()
print(json.dumps({"schema": 1, "release": "rc", "version": version, "commit": sha,
                  "message": "release: v" + version}))
"""


def _program(mark: str) -> str:
    return PROGRAM.replace("MARK", mark)


def _release_world(tmp_path: Path) -> World:
    """main holds the release program (writing `v1`); PR 1 changes it to write `v2`."""
    w = world(tmp_path)
    w.move_main({"scripts/rel.py": _program("v1")})
    w.pr(1, {"scripts/rel.py": _program("v2")}, title="Change the release program")
    w.pr(2, {"c.txt": "charlie\n"}, title="Add charlie")
    w.fetch()
    return w


def _run(**facts: object) -> ReleaseRun:
    def inputs(entries: object) -> ReleaseInputs:
        slot = {e.pr: {"number": e.pr, "labels": [], "headRefName": e.head_ref}
                for e in entries}  # type: ignore[attr-defined]  # fmt: skip
        return ReleaseInputs(tags={}, last_final=None, since=None, merged=[],
                             fr_sha=None, slot_prs=slot, **facts)  # type: ignore[arg-type]  # fmt: skip

    return ReleaseRun(program=(sys.executable, "scripts/rel.py"), inputs=inputs)


def _built_on(w: World, base: str, numbers: list[int], **kw: object) -> list:
    return build(
        w.checkout, base, [w.entry(n) for n in numbers], "merge", None, scope=SCOPE,
        slots=tuple(range(1, len(numbers) + 1)), scratch=w.scratch, **kw,  # type: ignore[arg-type]
    )  # fmt: skip


def _show(w: World, sha: str, path: str) -> str:
    return git(w.origin, "show", f"{sha}:{path}")


def test_each_slot_ends_with_its_release_and_the_next_builds_on_the_merge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = _release_world(tmp_path)
    base = w.main()
    monkeypatch.setenv("GH_TOKEN", "a-secret-the-program-must-not-see")
    seen: list[QueueBuiltEvent] = []
    one, two = _built_on(w, base, [1, 2], release=_run(), record=seen.append)
    for b in (one, two):
        assert b.release is not None and w.remote(slot_ref(SCOPE, b.slot)) == b.release.sha
        assert git(w.origin, "rev-list", "--parents", "-1", b.release.sha).split()[1:] == [b.sha]
    # slot 2 is the merge of slot 1's merge commit and PR 2's head, never of its release
    assert git(w.origin, "rev-list", "--parents", "-1", two.sha).split()[1:] == [one.sha, w.head(2)]
    assert _show(w, one.release.sha, "release.txt") == "v1 token=absent prs=[1]"
    assert _show(w, two.release.sha, "release.txt") == "v1 token=absent prs=[1, 2]"
    assert (one.release.kind, one.release.version, two.release.version) == ("rc", "1.0.1", "1.0.2")
    assert [(e.sha, e.release) for e in seen] == [(one.sha, one.release), (two.sha, two.release)]
    from fr.queue_slot import slot_heads

    assert slot_heads(w.clone, two.tip, "origin/main") == (("feat/pr-1", None), ("feat/pr-2", None))


def test_only_a_release_directly_on_main_can_have_no_candidates(tmp_path: Path) -> None:
    from fr.queue_slot import Release, marked, slot_heads

    from tests.integration.test_queue_trial import build_release_only

    w = _release_world(tmp_path)
    release = build_release_only(w)
    assert slot_heads(w.clone, release.sha, "origin/main") == ()
    git(w.clone, "checkout", "--detach", "-q", w.main())
    git(w.clone, "commit", "--allow-empty", "-qm",
        marked("product (#1)", Release(previous=w.main(), only=True)))  # fmt: skip
    with pytest.raises(ValueError, match="release"):
        slot_heads(w.clone, git(w.clone, "rev-parse", "HEAD"), "origin/main")
    one, _ = _built_on(w, w.main(), [1, 2])
    git(w.clone, "checkout", "--detach", "-q", one.sha)
    git(w.clone, "commit", "--allow-empty", "-qm",
        marked("release: v1.2.3", Release(previous=one.sha, only=True)))  # fmt: skip
    with pytest.raises(ValueError, match="release"):
        slot_heads(w.clone, git(w.clone, "rev-parse", "HEAD"), "origin/main")


def test_the_program_is_mains_copy_until_the_train_that_changed_it_lands(tmp_path: Path) -> None:
    w = _release_world(tmp_path)
    base = w.main()
    one, two = _built_on(w, base, [1, 2], release=_run())
    # PR 1 changed the program, and slot 1 holds it: this train still runs main's copy
    assert _show(w, one.release.sha, "scripts/rel.py") == _program("v2").strip()
    assert _show(w, one.release.sha, "release.txt").startswith("v1 ")
    assert _show(w, two.release.sha, "release.txt").startswith("v1 ")
    result = land_push(w.checkout, default="main", base=base, landings=landings_of([one, two]),
                       method="merge", release=two.release.sha)  # fmt: skip
    assert result.outcome == "landed" and w.main() == two.release.sha
    w.pr(3, {"d.txt": "delta\n"}, title="Add delta")
    w.fetch()
    (three,) = _built_on(w, w.main(), [3], release=_run())
    assert _show(w, three.release.sha, "release.txt").startswith("v2 ")


def test_a_program_that_refuses_builds_no_slot(tmp_path: Path) -> None:
    w = _release_world(tmp_path)

    def inputs(entries: object) -> ReleaseInputs:
        return ReleaseInputs(tags={}, last_final=None, since=None, merged=[],
                             fr_sha=None, unknown=None)  # fmt: skip

    run = ReleaseRun(program=(sys.executable, "-c", "import sys; print('{}'); sys.exit(3)"),
                     inputs=inputs)  # fmt: skip
    with pytest.raises(MergeStopError, match="release program"):
        _built_on(w, w.main(), [2], release=run)
    assert w.checkout.remote_sha(slot_ref(SCOPE, 1)) is None


def test_unreadable_release_facts_build_no_slot(tmp_path: Path) -> None:
    w = _release_world(tmp_path)

    def inputs(entries: object) -> ReleaseInputs:
        raise ReleaseProgramError("the tags could not be read")

    run = ReleaseRun(program=(sys.executable, "scripts/rel.py"), inputs=inputs)
    with pytest.raises(MergeStopError, match="tags could not be read"):
        _built_on(w, w.main(), [2], release=run)
    assert w.checkout.remote_sha(slot_ref(SCOPE, 1)) is None


PLANTER = """\
import argparse, json, os, pathlib, subprocess
p = argparse.ArgumentParser()
p.add_argument("--tree"); p.add_argument("--facts")
a = p.parse_args()
tree = pathlib.Path(a.tree)
def run(*args):
    return subprocess.run(["git", *args], cwd=tree, capture_output=True, text=True)
gitdir = run("rev-parse", "--absolute-git-dir").stdout.strip()
common = run("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
run("update-ref", "refs/heads/planted", "HEAD")
run("config", "core.hooksPath", "/nonexistent/planted-hooks")
(tree / "c.txt").write_text("released\\n")
git = ["-c", "user.name=bot", "-c", "user.email=bot@example.invalid", "-c", "commit.gpgsign=false"]
run(*git, "commit", "-qam", "release: v1.0.1")
print(json.dumps({"schema": 1, "release": "rc", "version": "1.0.1",
                  "message": "release: v1.0.1\\n\\ngitdir " + gitdir + "\\ncommon " + common,
                  "cwd_has_git": os.path.exists(".git")}))
"""


def test_the_program_runs_in_a_sandbox_that_shares_no_git_dir_with_the_driver(
    tmp_path: Path,
) -> None:
    """Security review p9 (HIGH): the program and the slot's tree never reach the driver's
    clone. It runs from a git-less copy of main's tip, on a throwaway repository of its own;
    the driver takes the resulting files back itself and makes the release commit."""
    w = world(tmp_path)
    w.move_main({"scripts/rel.py": PLANTER})
    w.pr(2, {"c.txt": "charlie\n"}, title="Add charlie")
    w.fetch()
    (two,) = _built_on(w, w.main(), [2], release=_run())
    assert two.release is not None
    message = git(w.origin, "log", "-1", "--format=%B", two.release.sha)
    gitdir = next(line for line in message.splitlines() if line.startswith("gitdir "))
    clone_git = str((w.checkout.path / ".git").resolve())
    assert clone_git not in gitdir and clone_git not in message, message
    assert _show(w, two.release.sha, "c.txt") == "released"
    assert git(w.origin, "rev-list", "--parents", "-1", two.release.sha).split()[1:] == [two.sha]
    refs = git(w.checkout.path, "for-each-ref", "--format=%(refname)")
    assert "planted" not in refs
    hooks = subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=w.checkout.path,
                           capture_output=True, text=True).stdout  # fmt: skip
    assert "planted" not in hooks


LINK_PROGRAM = """\
import argparse, json, pathlib, subprocess
p = argparse.ArgumentParser()
p.add_argument("--tree"); p.add_argument("--facts")
a = p.parse_args()
tree = pathlib.Path(a.tree)
surface = tree / "package.json"
surface.write_text(surface.read_text() + "bumped\\n")  # as version_surfaces would, by path
git = ["git", "-c", "user.name=bot", "-c", "user.email=bot@example.invalid"]
subprocess.run([*git, "commit", "-qam", "release: v1.0.1"], cwd=tree, check=True)
print(json.dumps({"schema": 1, "release": "rc", "version": "1.0.1", "message": "release: v1.0.1"}))
"""


def test_a_version_surface_the_slot_made_a_symlink_never_reaches_the_host(tmp_path: Path) -> None:
    """Review p9-r2: a PR that turns a file the program rewrites into a symlink to a host path
    gets neither a read nor a write of that host file, and no slot is built: the sandbox checks
    links out as plain files, and a change to a path that is a link in the slot is refused."""
    host = tmp_path / "host.json"
    host.write_text('{"version": "1.0.0"}\n')
    w = world(tmp_path)
    w.move_main({"scripts/rel.py": LINK_PROGRAM, "package.json": '{"version": "1.0.0"}\n'})
    w.pr(2, {"c.txt": "charlie\n"}, title="Add charlie", links={"package.json": str(host)})
    w.fetch()
    with pytest.raises(MergeStopError, match="package.json.*symlink"):
        _built_on(w, w.main(), [2], release=_run())
    assert host.read_text() == '{"version": "1.0.0"}\n'
    assert w.checkout.remote_sha(slot_ref(SCOPE, 1)) is None


SAME_PROGRAM = """\
import json
print(json.dumps({"schema": 1, "release": "final", "version": "1.0.1", "commit": "0" * 40,
                  "message": "release: v1.0.1"}))
"""


@pytest.mark.parametrize("landed", ["release: v1.0.1", "release: v1.0.2", None])
def test_a_slot_carries_again_a_landed_release_that_was_not_tagged(
    tmp_path: Path, landed: str | None
) -> None:
    """Review p1-r34: the files say the refused release's number, so its next commit changes no
    file. With no such release on main, a program that changed nothing still builds nothing."""
    w = world(tmp_path)
    w.move_main({"scripts/rel.py": SAME_PROGRAM})
    if landed:
        w.move_main({"package.json": '{"version": "1.0.1"}\n'}, message=landed)
    w.pr(2, {"c.txt": "charlie\n"}, title="Add charlie")
    w.fetch()
    if landed != "release: v1.0.1":
        with pytest.raises(MergeStopError, match="changed no file"):
            _built_on(w, w.main(), [2], release=_run())
        return
    (one,) = _built_on(w, w.main(), [2], release=_run())
    assert one.release is not None and one.release.version == "1.0.1"
    assert w.remote(slot_ref(SCOPE, 1)) == one.release.sha
    assert git(w.origin, "rev-parse", f"{one.release.sha}^{{tree}}") == git(
        w.origin, "rev-parse", f"{one.sha}^{{tree}}")  # fmt: skip
