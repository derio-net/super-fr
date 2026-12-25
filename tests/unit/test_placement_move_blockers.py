"""`fr placement move` refuses while work is in flight (spec 2026-12-09-quiet-cutover R44;
plan 2026-12-07-cutover phase 4, task 3).

A queue entry building, testing or green, a close-out under way, an open archive, close-out
or triage-state PR, or an unreleased change fragment on the default branch: each is named
on its own line, and the move writes nothing. The queue and close-out reads are a port the
command fills from the triage state (`fr.triage.move_blockers`), so `fr.placement` imports
no `fr.triage`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fr.placement import move

from tests.unit.settings_repo import git
from tests.unit.test_placement_move import _home, _merge, _origin, repo_with_artifacts

__all__ = ["_home"]  # the autouse fixture: HOME, the git dates, the caches

SLUG = "derio-net/widgets"


def _run(root: Path, **kw: Any) -> list[str]:
    lines: list[str] = []
    move.move(root, "quiet", emit=lines.append, **kw)
    return lines


def _nothing_written(root: Path) -> None:
    origin = _origin(root)
    assert not git(origin, "branch", "--list", "fr").strip()
    assert not git(origin, "branch", "--list", "fr-config").strip()
    assert not move.state_path(root).exists()


@pytest.fixture
def forge_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """The origin reads as a forge repo (the fixture's origin is a local bare one)."""
    monkeypatch.setattr(move, "_origin_slug", lambda root: SLUG)


def test_each_blocker_is_named_on_its_own_line_and_nothing_is_written(
    tmp_path: Path, forge_url: None
) -> None:
    root = repo_with_artifacts(tmp_path)
    _merge(root, "chore/fragment", {".changes/feat-x.yaml": "bump: patch\nsummary: x\n"})
    git(root, "fetch", "-q", "origin")

    def queue(_root: Path) -> list[str]:
        return [
            f"queue entry b1 of {SLUG} is testing",
            "batch b2's close-out is under way",
        ]

    def forge(_slug: str) -> list[str]:
        return ["chore/archive-2026-01-01-alpha", "feat/unrelated", "chore/triage-state-s-1"]

    with pytest.raises(move.MoveError) as e:
        _run(root, forge=forge, queue=queue)
    lines = str(e.value).splitlines()
    assert any(line.strip() == f"queue entry b1 of {SLUG} is testing" for line in lines)
    assert any(line.strip() == "batch b2's close-out is under way" for line in lines)
    assert any("chore/archive-2026-01-01-alpha" in line for line in lines)
    assert any("chore/triage-state-s-1" in line for line in lines)
    assert not any("feat/unrelated" in line for line in lines)
    assert any(".changes/feat-x.yaml" in line for line in lines)
    _nothing_written(root)


@pytest.mark.parametrize(
    "head",
    [
        "chore/archive-x",
        "chore/closeout-x",
        "chore/triage-state-x",
        "chore/debt-archive-sweep",  # the debt sweep's archive PR (review p4-r5)
    ],
)
def test_an_open_bookkeeping_pr_blocks(tmp_path: Path, forge_url: None, head: str) -> None:
    root = repo_with_artifacts(tmp_path)
    with pytest.raises(move.MoveError, match=head):
        _run(root, forge=lambda _s: [head], queue=lambda _r: [])
    _nothing_written(root)


def test_with_no_blocker_the_move_proceeds(tmp_path: Path, forge_url: None) -> None:
    root = repo_with_artifacts(tmp_path)
    out = "\n".join(_run(root, forge=lambda _s: ["feat/other"], queue=lambda _r: []))
    assert "moved to placement quiet" in out


def test_a_forge_that_cannot_be_read_refuses(tmp_path: Path, forge_url: None) -> None:
    root = repo_with_artifacts(tmp_path)

    def broken(_slug: str) -> list[str]:
        raise OSError("connection refused")

    with pytest.raises(move.MoveError, match="open PRs .* could not be read"):
        _run(root, forge=broken, queue=lambda _r: [])
    _nothing_written(root)


def test_a_local_origin_has_no_pr_to_read_and_says_so(tmp_path: Path) -> None:
    root = repo_with_artifacts(tmp_path)

    def never(_slug: str) -> list[str]:
        raise AssertionError("no forge is read for a local origin")

    out = "\n".join(_run(root, forge=never, queue=lambda _r: []))
    assert "no forge URL" in out and "open PRs" in out
    assert "moved to placement quiet" in out


def test_a_change_fragment_on_the_default_branch_blocks_but_its_readme_does_not(
    tmp_path: Path,
) -> None:
    root = repo_with_artifacts(tmp_path)  # holds .changes/README.md
    assert move.blockers(root, forge=None, queue=None, emit=lambda _l: None) == []
    _merge(root, "chore/fragment", {".changes/feat-y.yaml": "bump: minor\nsummary: y\n"})
    git(root, "fetch", "-q", "origin")
    found = move.blockers(root, forge=None, queue=None, emit=lambda _l: None)
    assert len(found) == 1 and ".changes/feat-y.yaml" in found[0]


# --- the triage reader the command fills the port with -----------------------------------


def _judgements(home: Path, scope: str, doc: dict[str, Any]) -> None:
    import yaml

    path = home / ".cache" / "fr" / "triage" / scope / "judgements.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False))


NOW = datetime(2026, 1, 1, tzinfo=UTC).isoformat()


def test_the_triage_reader_names_a_queue_entry_in_flight_and_a_started_closeout(
    tmp_path: Path, _home: Path
) -> None:
    from fr.triage.move_blockers import busy

    sha = "c" * 40
    _judgements(
        _home,
        "derio-net--widgets",
        {
            "schema": 16,
            "tiers": [{"n": 1, "title": "now"}],
            "issues": {"widgets#1": {"tier": 1}, "widgets#2": {"tier": 1}},
            "batches": [
                {"id": "b1", "title": "one", "ids": ["widgets#1"]},
                {
                    "id": "b2",
                    "title": "two",
                    "ids": ["widgets#2"],
                    "events": [
                        {"kind": "closeout", "at": NOW, "runner": "fake", "handle": "h"}
                    ],
                },
            ],
            "queues": [
                {
                    "repo": SLUG,
                    "wave": 1,
                    "scope": "s-1",
                    "base": "m" * 40,
                    "events": [
                        {"kind": "queue_open", "at": NOW},
                        {
                            "kind": "queue_built", "at": NOW, "slot": 1, "sha": sha,
                            "entry": {"batch": "b1"}, "head": "h1", "patch_id": "p",
                            "base": "m" * 40, "parent": "m" * 40,
                        },
                    ],
                }
            ],
        },
    )  # fmt: skip
    lines = busy(SLUG)
    assert any("b1" in line and "in train" in line for line in lines), lines
    assert any("b2" in line and "close-out" in line for line in lines), lines
    assert busy("derio-net/other") == []


def test_the_triage_reader_finds_nothing_without_triage_state(_home: Path) -> None:
    from fr.triage.move_blockers import busy

    assert busy(SLUG) == []


def test_only_fr_shaped_change_fragments_block_a_changie_repo_moves(tmp_path: Path) -> None:
    """Review p4-r2: `.changes/<slug>.yaml` holding exactly `bump` and `summary` is fr's
    convention (`scripts/changes.py`); another tool's files below `.changes/` are not."""
    root = repo_with_artifacts(tmp_path)
    _merge(
        root,
        "chore/changie",
        {
            ".changes/unreleased/Added-20260101.yaml": "kind: Added\nbody: x\ntime: t\n",
            ".changes/v1.0.0.md": "## v1.0.0\n",
            ".changes/header.tpl.md": "# changelog\n",
            ".changes/other.yaml": "bump: patch\nsummary: x\nextra: y\n",
            ".changes/nested/feat-z.yaml": "bump: patch\nsummary: z\n",
        },
    )
    git(root, "fetch", "-q", "origin")
    assert move.blockers(root, forge=None, queue=None, emit=lambda _l: None) == []


def test_a_default_branch_that_cannot_be_read_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p4-r9: with no default ref fr cannot tell that no fragment is unreleased."""
    from fr.placement import merged

    root = repo_with_artifacts(tmp_path)
    monkeypatch.setattr(merged, "default_ref", lambda _root: (None, "origin/HEAD is unset"))
    found = move.blockers(root, forge=None, queue=None, emit=lambda _l: None)
    assert len(found) == 1 and "default branch could not be read" in found[0], found


def test_an_open_pr_list_the_forge_truncates_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p4-r9: a list cut at the read's limit is not every open PR."""
    import fr.hostclient

    seen: list[int] = []

    class Client:
        def list_open_prs(self, slug: str, limit: int) -> list[dict[str, str]]:
            seen.append(limit)
            return [{"headRefName": f"feat/{n}"} for n in range(limit)]

    monkeypatch.setattr(fr.hostclient, "client_for_url", lambda url: Client())
    root = repo_with_artifacts(tmp_path)
    with pytest.raises(RuntimeError, match="more than"):
        move._forge_open_heads(root, SLUG)
    assert seen and seen[0] > move.OPEN_PR_LIMIT


def test_the_debt_sweeps_head_is_read_from_its_owner() -> None:
    from fr.debt import sweep

    assert sweep.BRANCH in move.BOOKKEEPING_HEADS


def test_the_triage_reader_names_a_collected_closeout_under_way(_home: Path) -> None:
    """Review p4-r4: a collected close-out's start marker, neither merged nor closed and
    with no member close-out event yet, is a close-out under way."""
    from fr.triage.move_blockers import busy

    marker = {"repo": SLUG, "item": f"{SLUG}/run/closeout-2026-01-01-1", "at": NOW}
    _judgements(
        _home,
        "derio-net--widgets",
        {
            "schema": 16,
            "closeouts": [
                {**marker, "branch": "chore/closeout-2026-01-01-1"},
                {**marker, "branch": "chore/closeout-2026-01-01-2", "merged": True},
                {**marker, "branch": "chore/closeout-2026-01-01-3", "closed": True},
            ],
        },
    )
    lines = busy(SLUG)
    assert len(lines) == 1
    assert f"collected close-out chore/closeout-2026-01-01-1 of {SLUG} is under way" in lines[0]
    assert f"fr triage reconcile-closeout --item {marker['item']}" in lines[0]


# --- the durable state branches (review p4-r3) ---------------------------------------------


def _in_flight_doc() -> dict[str, Any]:
    sha = "c" * 40
    return {
        "schema": 16,
        "tiers": [{"n": 1, "title": "now"}],
        "issues": {"widgets#1": {"tier": 1}},
        "batches": [{"id": "b1", "title": "one", "ids": ["widgets#1"]}],
        "queues": [
            {
                "repo": SLUG, "wave": 1, "scope": "s-1", "base": "m" * 40,
                "events": [
                    {"kind": "queue_open", "at": NOW},
                    {
                        "kind": "queue_built", "at": NOW, "slot": 1, "sha": sha,
                        "entry": {"batch": "b1"}, "head": "h1", "patch_id": "p",
                        "base": "m" * 40, "parent": "m" * 40,
                    },
                ],
            }
        ],
    }  # fmt: skip


def _push_state_branch(tmp_path: Path, remote: Path, scope_id: str, doc: dict[str, Any]) -> None:
    import yaml

    work = tmp_path / f"state-{scope_id}"
    git(tmp_path, "init", "-q", "-b", "state", str(work))
    (work / "judgements.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    git(work, "add", "-A")
    git(work, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "state")
    git(work, "push", "-q", str(remote), f"HEAD:refs/heads/fr-triage/{scope_id}")


def test_the_triage_reader_reads_the_durable_state_branch_with_no_cache(
    tmp_path: Path, _home: Path
) -> None:
    """Another host's driver: its state is on `fr-triage/<scope-id>`, not in this cache."""
    from fr.triage.move_blockers import busy

    root = repo_with_artifacts(tmp_path)
    _push_state_branch(tmp_path, _origin(root), "s-0a1b2c3d", _in_flight_doc())
    lines = busy(SLUG, product=root, state_remote=lambda slug: str(_origin(root)))
    assert any("b1" in line and "in train" in line for line in lines), lines
    assert not git(root, "for-each-ref", "refs/fr/move-blockers").strip()  # nothing left


def test_the_triage_reader_refuses_when_no_state_branch_can_be_read(
    tmp_path: Path, _home: Path
) -> None:
    from fr.triage.move_blockers import busy

    root = repo_with_artifacts(tmp_path)
    git(root, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    lines = busy(SLUG, product=root, state_remote=lambda slug: str(tmp_path / "gone.git"))
    # origin, and the state repo the product's settings declare (`example/widgets-state`)
    assert len(lines) == 2 and all("could not be read" in line for line in lines), lines


def test_the_triage_reader_finds_nothing_on_a_remote_with_no_state_branch(
    tmp_path: Path, _home: Path
) -> None:
    from fr.triage.move_blockers import busy

    root = repo_with_artifacts(tmp_path)
    assert busy(SLUG, product=root, state_remote=lambda slug: str(_origin(root))) == []


# --- only a scope that covers the product is read (batch-driver-fixes R10, R11; #2179) ------

CUT = "derio-net--" + "x" * 60 + "-0a1b2c3d"
"""A long group's directory name: cut at 80 characters, ending in a hash."""


def _scope_dir(home: Path, name: str, **files: str) -> Path:
    path = home / ".cache" / "fr" / "triage" / name
    path.mkdir(parents=True, exist_ok=True)
    for file, text in files.items():
        (path / {"facts": "facts.json", "judgements": "judgements.yaml",
                 "durable": "scope-durable.yaml"}[file]).write_text(text)  # fmt: skip
    return path


def _facts(kind: str, scope: str, *repos: str) -> str:
    import json

    return json.dumps({"schema": 1, "kind": kind, "scope": scope, "repos": list(repos)})


@pytest.mark.parametrize(
    ("name", "facts", "answer"),
    [
        ("derio-net--widgets", None, True),
        ("derio-net", None, True),
        ("acme--tools+derio-net--widgets", None, True),
        ("derio-net--widgets.pre-s1", None, True),
        ("derio-net--widgets.pre-s1-2", None, True),
        (CUT, _facts("group", CUT, "derio-net/Widgets"), True),
        ("mine", _facts("repo", "mine", SLUG), True),
        ("mine", _facts("org", "derio-net"), True),
        ("derio-net--other", None, False),
        ("elsewhere", None, False),
        ("acme--tools+derio-net--other", None, False),
        ("derio-net--widgets-extra", None, False),
        ("derio-net--other", "not json", False),
        (CUT, _facts("group", CUT, "derio-net/other"), False),
        (CUT, None, None),
        (CUT, "not json", None),
        (CUT, '{"kind": "group", "scope": "x", "repos": [1]}', None),
        (f"{CUT}.pre-s1", None, None),
    ],
)
def test_which_cached_scopes_cover_a_repo(
    _home: Path, name: str, facts: str | None, answer: bool | None
) -> None:
    from fr.triage.move_blockers import covers

    assert len(CUT) == 80
    where = _scope_dir(_home, name, **({"facts": facts} if facts is not None else {}))
    assert covers(where, SLUG) is answer
    assert covers(where, "Derio-Net/Widgets") is answer


def test_a_long_groups_own_name_is_one_covers_cannot_judge(_home: Path) -> None:
    """The cut is `Scope.name`'s: a real group whose name lost the product's part."""
    from fr.triage.model import Scope
    from fr.triage.move_blockers import covers

    group = Scope.group([SLUG, *(f"acme/{'y' * 30}-{n}" for n in range(4))])
    assert covers(_scope_dir(_home, group.name), SLUG) is None


def _busy(root: Path, gone: Path, asked: list[str]) -> list[str]:
    from fr.triage.move_blockers import busy

    def remote(slug: str) -> str:
        asked.append(slug)
        return str(gone if slug.endswith("/gone") else _origin(root))

    return busy(SLUG, product=root, state_remote=remote)


@pytest.mark.parametrize(
    "files",
    [
        {"durable": "state_repo: acme/gone\n"},
        {"durable": "state_repo: [\n"},
        {"judgements": "issues: [\n"},
    ],
)
def test_an_unrelated_scope_never_blocks_a_move(
    tmp_path: Path, _home: Path, files: dict[str, str]
) -> None:
    root = repo_with_artifacts(tmp_path)
    _scope_dir(_home, "derio-net--other", **files)
    asked: list[str] = []
    assert _busy(root, tmp_path / "gone.git", asked) == []
    assert "acme/gone" not in asked


@pytest.mark.parametrize("name", ["derio-net--widgets", CUT])
@pytest.mark.parametrize(
    "files", [{"durable": "state_repo: [\n"}, {"judgements": "issues: [\n"}]
)  # fmt: skip
def test_a_scope_that_covers_or_may_cover_still_refuses_unread(
    tmp_path: Path, _home: Path, name: str, files: dict[str, str]
) -> None:
    root = repo_with_artifacts(tmp_path)
    where = _scope_dir(_home, name, **files)
    (line,) = _busy(root, tmp_path / "gone.git", [])
    assert str(where) in line and "could not be read" in line


def test_a_gone_state_repo_names_every_scope_that_recorded_it_and_how_to_retire_it(
    tmp_path: Path, _home: Path
) -> None:
    root = repo_with_artifacts(tmp_path)
    dirs = [
        _scope_dir(_home, name, durable="state_repo: acme/gone\n")
        for name in ("derio-net", "derio-net--widgets")
    ]
    _scope_dir(_home, "derio-net--other", durable="state_repo: acme/gone\n")
    (line,) = _busy(root, tmp_path / "gone.git", [])
    assert "acme/gone could not be read" in line
    assert all(str(d) in line for d in dirs) and "derio-net--other" not in line
    assert f"out of the triage cache ({dirs[0].parent})" in line and "files are kept" in line
    assert "fr triage scope retire <id> --yes" in line
    assert "triage.state_repo" not in line


def test_a_gone_state_repo_the_product_declares_names_the_setting(
    tmp_path: Path, _home: Path
) -> None:
    root = repo_with_artifacts(tmp_path)  # its settings declare `example/widgets-state`
    where = _scope_dir(_home, "derio-net--widgets", durable="state_repo: Example/Widgets-State\n")
    from fr.triage.move_blockers import busy

    gone = str(tmp_path / "gone.git")
    lines = busy(SLUG, product=root, state_remote=lambda slug: gone)
    assert len(lines) == 1 and "`triage.state_repo`" in lines[0], lines
    assert str(where) not in lines[0]


def test_the_adopt_quiet_inventory_holds_only_covering_scopes_state_repos(_home: Path) -> None:
    from fr.commands.placement_cmd import _inventory

    _scope_dir(_home, "derio-net--widgets", durable="state_repo: acme/state\n")
    _scope_dir(_home, "derio-net--other", durable="state_repo: acme/gone\n")
    _scope_dir(_home, "elsewhere", judgements="issues: [\n", durable="state_repo: [\n")
    answer = _inventory(
        {"repo": SLUG, "product": None, "switch": None, "rules": [], "files": [],
         "branches": {}, "heads": [], "fragments": {}}
    )  # fmt: skip
    assert (answer["state_repos"], answer["busy"]) == (["acme/state"], [])
