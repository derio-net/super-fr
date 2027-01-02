"""`fr triage overview`'s snapshot handling (wave-driver R16, R17; review ri-2, ri-4, ri-5).

Every state directory and every git repo is under tmp_path; the repo under test is
never read or written.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml
from fr.cli import app
from fr.triage.snapshot import KEEP, store_snapshot, take_snapshot
from typer.testing import CliRunner

from tests.unit.triage_board_fixtures import busy, issue

SCOPE = "example-org/widgets"


def _state(tmp_path: Path) -> Path:
    state = tmp_path / "state"
    state.mkdir()
    f, jd = busy()
    (state / "facts.json").write_text(json.dumps(f.to_json()), encoding="utf-8")
    (state / "judgements.yaml").write_text(
        yaml.safe_dump(jd.model_dump(mode="json", by_alias=True, exclude_none=True)),
        encoding="utf-8",
    )
    return state


def _render(state: Path, *extra: str, repo: str = SCOPE) -> str:
    result = CliRunner().invoke(
        app, ["triage", "overview", "--repo", repo, "--dir", str(state), *extra]
    )
    assert result.exit_code == 0, result.output
    return result.output


def _snaps(state: Path) -> list[Path]:
    return sorted((state / "snapshots").glob("*.json"))


def _matrix(root: Path, rows: dict[str, str]) -> Path:
    """*rows* as acceptance fragments of the checkout at *root*; returns *root*."""
    from tests.unit.acceptance_helpers import write_fragments

    root.mkdir(parents=True, exist_ok=True)
    write_fragments(
        root,
        [
            {
                "id": rid,
                "capability": "cap",
                "acceptance": f"row {rid}",
                "origin": ["widgets:spec.md"],
                "levels": {},
                "status": status,
            }
            for rid, status in rows.items()
        ],
        repo="example-org/widgets",
    )
    return root


def _checkout(tmp_path: Path, origin: str, rows: dict[str, str]) -> Path:
    repo = tmp_path / "checkout"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "remote", "add", "origin", origin], cwd=repo, check=True)
    # A real clone records origin/HEAD. Without it `Checkout.default_branch()` falls
    # back to `git remote set-head origin --auto`, so any code path that resolves the
    # default branch would ask github.com for credentials — from a test.
    subprocess.run(
        ["git", "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"],
        cwd=repo,
        check=True,
    )
    _matrix(repo, rows)
    return repo


def _stored_acceptance(state: Path) -> dict[str, str] | None:
    doc = json.loads(_snaps(state)[-1].read_text(encoding="utf-8"))
    return None if doc["acceptance"] is None else doc["acceptance"]["rows"]


# ----------------------------------------------------------------- ri-2: which matrix


def test_a_checkout_of_the_triaged_repo_supplies_its_matrix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _checkout(tmp_path, f"https://github.com/{SCOPE}.git", {"row-a": "ci"})
    monkeypatch.chdir(repo / "docs")  # a subdirectory: the toplevel is what counts
    state = _state(tmp_path)
    _render(state)
    assert _stored_acceptance(state) == {"row-a": "ci"}


def test_a_checkout_of_another_repo_is_not_this_scopes_matrix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _checkout(tmp_path, "https://github.com/other-org/other.git", {"row-a": "ci"})
    monkeypatch.chdir(repo)
    state = _state(tmp_path)
    _render(state)
    assert _stored_acceptance(state) is None
    (state / "judgements.yaml").write_text(
        (state / "judgements.yaml").read_text(encoding="utf-8") + "\n", encoding="utf-8"
    )
    facts_doc = json.loads((state / "facts.json").read_text(encoding="utf-8"))
    facts_doc["issues"].append(issue(40))
    (state / "facts.json").write_text(json.dumps(facts_doc), encoding="utf-8")
    _render(state)
    page = (state / "overview.html").read_text(encoding="utf-8")
    assert "acceptance rows: not tracked for this scope" in page
    assert "Acceptance rows moved" not in page


def test_no_matrix_says_so_instead_of_dropping_the_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bare = tmp_path / "bare"
    bare.mkdir()
    monkeypatch.chdir(bare)
    state = _state(tmp_path)
    _render(state)
    assert _stored_acceptance(state) is None
    _render(state)
    page = (state / "overview.html").read_text(encoding="utf-8")
    assert "acceptance rows: not tracked for this scope" in page


def test_an_explicit_matrix_is_read_whatever_the_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bare = tmp_path / "bare"
    bare.mkdir()
    monkeypatch.chdir(bare)
    state = _state(tmp_path)
    # A repo no sibling checkout is named after; its facts must say so (gh#886).
    facts = json.loads((state / "facts.json").read_text(encoding="utf-8"))
    (state / "facts.json").write_text(json.dumps({**facts, "scope": "other-org--other"}))
    mx = _matrix(tmp_path / "elsewhere", {"row-z": "unwired"})
    _render(state, "--matrix", str(mx), repo="other-org/other")
    assert _stored_acceptance(state) == {"row-z": "unwired"}


# ------------------------------------------------------- ri-4: store only what was shown


def test_a_render_that_raises_leaves_no_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.commands.triage_cmd as cmd

    def boom(*_a: object, **_k: object) -> str:
        raise RuntimeError("render failed")

    monkeypatch.setattr(cmd, "render_issues", boom)
    state = _state(tmp_path)
    result = CliRunner().invoke(app, ["triage", "overview", "--repo", SCOPE, "--dir", str(state)])
    assert result.exit_code != 0
    assert _snaps(state) == [] and not (state / "overview.html").exists()
    assert not (state / "issues.html").exists()


def test_a_failed_prune_is_a_warning_not_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state(tmp_path)
    f, jd = busy()
    snap = take_snapshot(f, jd, acceptance=None)
    from datetime import UTC, datetime, timedelta

    t0 = datetime(2026, 10, 2, tzinfo=UTC)
    for n in range(KEEP + 2):
        store_snapshot(state, snap, t0 + timedelta(minutes=n))
    real_unlink = Path.unlink

    def deny(self: Path, *a: object, **k: object) -> None:
        if self.suffix == ".json" and self.parent.name == "snapshots":
            raise PermissionError("denied")
        real_unlink(self, *a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "unlink", deny)
    warnings: list[str] = []
    path = store_snapshot(state, snap, t0 + timedelta(days=1), warn=warnings.append)
    assert path.is_file() and warnings and "cannot prune" in warnings[0]
    # and through the command: exit 0, the warning is a line of output
    facts_doc = json.loads((state / "facts.json").read_text(encoding="utf-8"))
    facts_doc["issues"].append(issue(41))
    (state / "facts.json").write_text(json.dumps(facts_doc), encoding="utf-8")
    out = _render(state)
    assert "warning" in out and "cannot prune" in out
    assert (state / "overview.html").is_file()


# ---------------------------------------------- ri-5: a re-render keeps "Since last report"


def test_two_identical_renders_store_one_snapshot_and_keep_the_earlier_diff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bare = tmp_path / "bare"
    bare.mkdir()
    monkeypatch.chdir(bare)
    state = _state(tmp_path)
    _render(state)
    assert len(_snaps(state)) == 1
    facts_doc = json.loads((state / "facts.json").read_text(encoding="utf-8"))
    facts_doc["issues"].append(issue(40))
    (state / "facts.json").write_text(json.dumps(facts_doc), encoding="utf-8")
    _render(state)
    assert len(_snaps(state)) == 2
    _render(state)
    _render(state)
    assert len(_snaps(state)) == 2, "an identical board is not stored again"
    page = (state / "overview.html").read_text(encoding="utf-8")
    assert "<td>widgets#40</td>" in page, "the diff is still against the last different snapshot"
    assert "Nothing changed" not in page


def test_re_rendering_the_only_snapshot_says_nothing_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bare = tmp_path / "bare"
    bare.mkdir()
    monkeypatch.chdir(bare)
    state = _state(tmp_path)
    _render(state)
    _render(state)
    assert len(_snaps(state)) == 1
    assert "Nothing changed" in (state / "overview.html").read_text(encoding="utf-8")


# ------------------------------------------------ the board link (batch-board R13)


def test_the_render_command_links_the_board_only_when_board_html_exists(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _render(state)
    assert 'href="operations.html"' not in (state / "overview.html").read_text(encoding="utf-8")
    (state / "operations.html").write_text("<html></html>", encoding="utf-8")
    _render(state)
    assert 'href="operations.html"' in (state / "overview.html").read_text(encoding="utf-8")


# ------------------------------------- one name per page (triage-pages-ux R1-R3)


def _invoke(state: Path, *words: str) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["triage", *words, "--repo", SCOPE, "--dir", str(state)])
    return result.exit_code, result.output


def test_fr_triage_overview_writes_its_pages_and_removes_the_old_files(tmp_path: Path) -> None:
    """spec 2026-12-batch-triage-shell R10: both old files go, and nothing says a new name."""
    state = _state(tmp_path)
    for old in ("triage.html", "backlog.html"):
        (state / old).write_text("stale", encoding="utf-8")
    code, out = _invoke(state, "overview")
    assert code == 0, out
    assert (state / "overview.html").is_file() and (state / "issues.html").is_file()
    assert (state / "roadmap.html").is_file()
    assert not (state / "triage.html").exists(), "the old-named copy stays behind"
    assert not (state / "backlog.html").exists(), "the Backlog's copy stays behind"
    assert "is now" not in out
    written = f"wrote {state / 'overview.html'}, roadmap.html and issues.html"
    assert written in " ".join(out.split())


@pytest.mark.parametrize("old", ["backlog", "render"])
def test_an_old_name_says_the_new_one_then_does_the_same(tmp_path: Path, old: str) -> None:
    state = _state(tmp_path)
    (state / "backlog.html").write_text("stale", encoding="utf-8")
    code, out = _invoke(state, old)
    assert code == 0, out
    assert f"fr triage {old} is now fr triage overview" in out
    assert (state / "overview.html").is_file() and (state / "issues.html").is_file()
    assert not (state / "backlog.html").exists()
    assert "<h1>Overview</h1>" in (state / "overview.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("old", ["backlog", "render"])
def test_an_old_name_takes_the_options_of_the_new_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old: str
) -> None:
    bare = tmp_path / "bare"
    bare.mkdir()
    monkeypatch.chdir(bare)
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    state = _state(tmp_path)
    mx = _matrix(tmp_path / "elsewhere", {"row-z": "unwired"})
    code, out = _invoke(state, old, "--open", "--matrix", str(mx))
    assert code == 0, out
    assert opened == [(state / "overview.html").resolve().as_uri()]
    assert _stored_acceptance(state) == {"row-z": "unwired"}


def test_the_aliases_are_hidden_from_help() -> None:
    out = CliRunner().invoke(app, ["triage", "--help"]).output
    assert "overview" in out and "batches" in out
    assert not any(line.split()[:1] in (["render"], ["board"], ["backlog"]) for line in
                   (raw.strip("│ ") for raw in out.splitlines()))  # fmt: skip


def test_the_help_and_open_name_overview(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = " ".join(CliRunner().invoke(app, ["triage", "overview", "--help"]).output.split())
    assert (
        "Write the Overview, Roadmap and Issues pages" in out
        and "Open Overview in a browser" in out
    )
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    state = _state(tmp_path)
    assert _invoke(state, "overview", "--open")[0] == 0
    assert opened == [(state / "overview.html").resolve().as_uri()]


def _section_ids(page: str) -> list[str]:
    import re

    return re.findall(r'<(?:section|details)[^>]*\bid="([a-z-]+)"', page)


def test_with_only_board_both_pages_read_it_and_say_so(tmp_path: Path) -> None:
    state = _state(tmp_path)
    (state / "board").mkdir()
    (state / "board" / "manifest.yaml").write_text(
        yaml.safe_dump({"sections": ["batches", "prs", "needs", "since"]}), encoding="utf-8"
    )
    code, out = _invoke(state, "overview")
    assert code == 0, out
    overview = (state / "overview.html").read_text(encoding="utf-8")
    issues = (state / "issues.html").read_text(encoding="utf-8")
    ids = _section_ids(overview)
    assert ids.index("batches") < ids.index("needs-you-now") < ids.index("since-last-report")
    flat = " ".join(out.split())
    for title in ("Overview", "Issues"):
        assert f"{title}: no {title.lower()}/ directory" in flat
    assert "board/" in flat
    assert "manifest names `prs`, which is now on the Issues page; skipped" in flat
    assert "manifest names `needs`, which is now on the Overview page; skipped" in flat
    assert "now on the Issues page; skipped" in overview and "board/" in overview
    assert "now on the Overview page; skipped" in issues and "board/" in issues
    assert 'id="prs"' in issues and 'id="prs"' not in overview


def test_an_overview_directory_wins_over_backlog_and_backlog_over_board(tmp_path: Path) -> None:
    """R10: the manifest comes from overview/, else backlog/, else board/, with the note."""
    state = _state(tmp_path)
    for d in ("board", "backlog"):
        (state / d).mkdir()
    (state / "board" / "manifest.yaml").write_text("sections: [since]\n", encoding="utf-8")
    (state / "backlog" / "manifest.yaml").write_text(
        yaml.safe_dump({"sections": ["since", "waves"]}), encoding="utf-8"
    )
    code, out = _invoke(state, "overview")
    assert code == 0, out
    flat = " ".join(out.split())
    assert (
        "Overview: no overview/ directory, so its manifest and fragments are read from "
        "backlog/; copy them to overview/ to keep them once backlog/ is gone" in flat
    )
    ids = _section_ids((state / "overview.html").read_text(encoding="utf-8"))
    assert ids.index("since-last-report") < ids.index("waves")
    # the fallback is per page: Issues has no issues/ directory, so it still reads board/
    note = "Issues: no issues/ directory, so its manifest and fragments are read from board/"
    assert note in flat
    issues = (state / "issues.html").read_text(encoding="utf-8")
    assert "Issues: no issues/ directory" in " ".join(issues.split())
    assert "manifest names `since`, which is now on the Overview page; skipped" in issues

    (state / "overview").mkdir()
    (state / "overview" / "manifest.yaml").write_text(
        yaml.safe_dump({"sections": ["waves", "since"]}), encoding="utf-8"
    )
    code, out = _invoke(state, "overview")
    assert code == 0, out
    assert "no overview/ directory" not in " ".join(out.split())
    ids = _section_ids((state / "overview.html").read_text(encoding="utf-8"))
    assert ids.index("waves") < ids.index("since-last-report")


def test_a_manifest_that_does_not_name_other_waves_puts_it_after_its_entries(
    tmp_path: Path,
) -> None:
    """R11: an older manifest names the old five sections; the new one comes after them, in
    the default order, and the command says so."""
    state = _state(tmp_path)
    (state / "overview").mkdir()
    (state / "overview" / "manifest.yaml").write_text(
        yaml.safe_dump({"sections": ["since", "needs", "next-up", "waves", "batches"]}),
        encoding="utf-8",
    )
    code, out = _invoke(state, "overview")
    assert code == 0, out
    ids = _section_ids((state / "overview.html").read_text(encoding="utf-8"))
    order = ["since-last-report", "needs-you-now", "next-up", "waves", "batches", "other-waves"]
    assert [i for i in ids if i in order] == order
    assert (
        "Overview: the manifest does not name other-waves; they are shown after the entries "
        "it lists, in the default order" in " ".join(out.split())
    )
