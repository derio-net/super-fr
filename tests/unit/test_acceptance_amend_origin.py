"""`fr acceptance amend --op reword --origin` (PR #1437 review F2-F6, F9): a row still
pending on this branch has its origins corrected in place; a merged row's origins are
history and are refused, under `repo` and under quiet, where a merged row may be this
branch's own."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.acceptance.fold import clear_fold_cache
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import FRAGMENTS_REL
from tests.unit.test_acceptance_amend import SLUG_A, committed, fragment, git, invoke, merged_repo
from tests.unit.test_placement_merged import ROW, Product, _row
from tests.unit.test_placement_merged import quiet as quiet  # noqa: F401  (fixture)


def _add_pending(root: Path, monkeypatch: pytest.MonkeyPatch, *extra: str) -> None:
    res = invoke(
        root, monkeypatch, "add", "--id", "p", "--capability", "W", "--acceptance", "p works",
        "--status", "not-implemented", "--notes", "n",
        *(extra or ("--origin", f"spec:{SLUG_A}#R1")),
    )  # fmt: skip
    assert res.exit_code == 0, res.output


# --- repo placement ------------------------------------------------------------------


def test_repo_a_merged_rows_origin_is_refused(tmp_path: Path, monkeypatch) -> None:
    root = merged_repo(tmp_path)
    head = git(root, "rev-parse", "HEAD")
    res = invoke(
        root, monkeypatch, "amend", "--id", "r", "--op", "reword",
        "--origin", f"spec:{SLUG_A}#R2", "--why", "w",
    )  # fmt: skip
    assert res.exit_code == 2, res.output
    assert "merged" in res.output
    assert git(root, "rev-parse", "HEAD") == head


def test_repo_a_pending_rows_origin_is_corrected_in_place(tmp_path: Path, monkeypatch) -> None:
    root = merged_repo(tmp_path)
    _add_pending(root, monkeypatch)
    res = invoke(
        root, monkeypatch, "amend", "--id", "p", "--op", "reword",
        "--origin", f"spec:{SLUG_A}#R2", "--why", "the requirement was mistyped",
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    rows = {r["id"]: r for r in fragment(root, SLUG_A)["rows"]}
    assert rows["p"]["origin"] == [f"spec:{SLUG_A}#R2"]
    assert not fragment(root, SLUG_A).get("amendments")
    assert committed(root) == [f"{FRAGMENTS_REL}/{SLUG_A}.yaml"]


def test_repo_a_same_spec_correction_keeps_the_row_in_its_fragment(
    tmp_path: Path, monkeypatch
) -> None:
    """F6: `--feature legacy` put the row in legacy.yaml; correcting R1 to R2 of the same
    spec does not move it (only a changed set of spec slugs does)."""
    root = merged_repo(tmp_path)
    _add_pending(root, monkeypatch, "--origin", f"spec:{SLUG_A}#R1", "--feature", "legacy")
    res = invoke(
        root, monkeypatch, "amend", "--id", "p", "--op", "reword",
        "--origin", f"spec:{SLUG_A}#R2", "--why", "w",
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    assert (root / FRAGMENTS_REL / "legacy.yaml").is_file()
    assert [r["id"] for r in fragment(root, "legacy")["rows"]] == ["p"]
    assert "moved" not in res.output


def test_repo_a_moved_row_says_where_it_went(tmp_path: Path, monkeypatch) -> None:
    """F9: the CLI line says the row moved, not only "corrected in place"."""
    root = merged_repo(tmp_path)
    _add_pending(root, monkeypatch, "--origin", "spec:2026-03-03-typo#R1")
    res = invoke(
        root, monkeypatch, "amend", "--id", "p", "--op", "reword",
        "--origin", f"spec:{SLUG_A}#R1", "--why", "w",
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    assert f"moved to {FRAGMENTS_REL}/{SLUG_A}.yaml" in " ".join(res.output.split())


def test_repo_a_line_anchored_origin_is_refused(tmp_path: Path, monkeypatch) -> None:
    """F4: `add` refuses a `#L<n>` origin, so the correction does too."""
    root = merged_repo(tmp_path)
    _add_pending(root, monkeypatch)
    head = git(root, "rev-parse", "HEAD")
    res = invoke(
        root, monkeypatch, "amend", "--id", "p", "--op", "reword",
        "--origin", "widget:tests/test_w.py#L1", "--why", "w",
    )  # fmt: skip
    assert res.exit_code == 2, res.output
    assert "line anchor" in res.output
    assert git(root, "rev-parse", "HEAD") == head


def test_repo_pending_is_judged_after_fetching_the_default_ref(tmp_path: Path, monkeypatch) -> None:
    """F5: the row merged on origin while this clone had not fetched; the correction
    fetches first and refuses, instead of moving a merged row (which left a fold that
    no longer loads after the next fetch)."""
    root = merged_repo(tmp_path)
    _add_pending(root, monkeypatch)
    old = git(root, "rev-parse", "refs/remotes/origin/main").strip()
    git(root, "push", "-q", "origin", "feat/b:main")  # the PR merges
    git(root, "update-ref", "refs/remotes/origin/main", old)  # not fetched here
    head = git(root, "rev-parse", "HEAD")
    res = invoke(
        root, monkeypatch, "amend", "--id", "p", "--op", "reword",
        "--origin", "spec:2026-09-09-x#R1", "--why", "w",
    )  # fmt: skip
    assert res.exit_code == 2, res.output
    assert "merged" in res.output
    assert git(root, "rev-parse", "HEAD") == head


# --- quiet: a merged row may be this branch's own ---------------------------------------


def _own_merged(q: Product) -> Path:
    from tests.unit.settings_repo import git as g

    q.feature("a", rows=[_row(ROW)])
    q.merge("a")
    g(q.root, "checkout", "-q", "feat/a")
    clear_fold_cache()
    return q.feature_root("a") / KIND_DIRS["acceptance-fragment"] / "a.yaml"


def _quiet_fr(q: Product, *args: str):
    clear_fold_cache()
    return CliRunner().invoke(app, list(args), env={**os.environ, "FR_REPO_ROOT": str(q.root)})


def test_quiet_an_own_merged_rows_origin_is_refused(quiet: Product) -> None:
    """F2: under quiet the branch's own merged rows were read as pending."""
    frag = _own_merged(quiet)
    before = frag.read_text()
    res = _quiet_fr(
        quiet, "acceptance", "amend", "--id", ROW, "--op", "reword",
        "--origin", "widgets:README.md", "--why", "w",
    )  # fmt: skip
    assert res.exit_code == 2, res.output
    assert "merged" in res.output
    assert frag.read_text() == before


def test_quiet_set_status_on_an_own_merged_row_writes_an_amendment(quiet: Product) -> None:
    """The same hole in `set-status` (pre-existing): a merged row changes only by
    amendment (R16), so the row's definition is left as merged and `check` is clean. Once
    the feature has merged its own root is frozen even for its own branch (R6, R8a, review
    p8-r3): the amendment goes to its ledger root, and the merged fragment is untouched."""
    import yaml
    from fr.acceptance.amend import branch_refusals

    frag = _own_merged(quiet)
    before = frag.read_text()
    res = _quiet_fr(
        quiet, "acceptance", "set-status", "--id", ROW, "--status", "unwired",
        "--notes", "its test landed after the merge", "--feature", "a",
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    assert frag.read_text() == before
    ledger = quiet.space.root / "ledger/feat__a" / KIND_DIRS["acceptance-fragment"] / "a.yaml"
    data = yaml.safe_load(ledger.read_text())
    assert not data.get("rows")
    assert [(a["row"], a["op"]) for a in data["amendments"]] == [(ROW, "set-status")]
    clear_fold_cache()
    assert branch_refusals(quiet.root, fetch=False).errors == []


# --- #1439: an origin-only reword keeps the row's own statement (spec 2026-11-17 R1, R2) ---


def _pending_with_reword(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Row `p` pending on this branch ("p works"), and a pending `reword` amendment
    of it ("p works better")."""
    _add_pending(root, monkeypatch)
    res = invoke(
        root, monkeypatch, "amend", "--id", "p", "--op", "reword",
        "--acceptance", "p works better", "--why", "sharper", "--feature", SLUG_A,
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    assert fragment(root, SLUG_A)["amendments"][0]["acceptance"] == "p works better"


def test_origin_only_reword_keeps_the_rows_own_statement_under_a_pending_reword(
    tmp_path: Path, monkeypatch
) -> None:
    """R1: the fold says "p works better" (the amendment); the row's own definition
    still says "p works", and the origin correction must not restate the amendment in
    it."""
    root = merged_repo(tmp_path)
    _pending_with_reword(root, monkeypatch)
    before = fragment(root, SLUG_A)
    res = invoke(
        root, monkeypatch, "amend", "--id", "p", "--op", "reword",
        "--origin", f"spec:{SLUG_A}#R2", "--why", "the requirement was mistyped",
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    after = fragment(root, SLUG_A)
    row = next(r for r in after["rows"] if r["id"] == "p")
    old = next(r for r in before["rows"] if r["id"] == "p")
    assert row["acceptance"] == old["acceptance"] == "p works"
    assert row["capability"] == old["capability"]
    assert row["origin"] == [f"spec:{SLUG_A}#R2"]
    assert after["amendments"] == before["amendments"]


@pytest.mark.parametrize(
    ("row", "op"),
    [("r", "reword"), ("nope", "reword"), ("p", "set-status")],
    ids=["merged-row", "unknown-row", "non-reword-op"],
)
def test_origin_only_reword_refusals_still_change_nothing(
    tmp_path: Path, monkeypatch, row: str, op: str
) -> None:
    """R2: the refusals are today's, and no byte moves."""
    root = merged_repo(tmp_path)
    _pending_with_reword(root, monkeypatch)
    head = git(root, "rev-parse", "HEAD")
    frags = {p: p.read_bytes() for p in (root / FRAGMENTS_REL).glob("*.yaml")}
    res = invoke(
        root, monkeypatch, "amend", "--id", row, "--op", op,
        "--origin", f"spec:{SLUG_A}#R2", "--why", "w",
    )  # fmt: skip
    assert res.exit_code == 2, res.output
    assert git(root, "rev-parse", "HEAD") == head
    assert {p: p.read_bytes() for p in (root / FRAGMENTS_REL).glob("*.yaml")} == frags
    assert not git(root, "status", "--porcelain")
