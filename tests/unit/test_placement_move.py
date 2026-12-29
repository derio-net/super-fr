"""`fr placement move` (spec 2026-11-04-repo-feature-settings R27; plan
2026-11-12-placement-resolver phase 7, task 1).

A move copies, verifies, switches and removes, each step idempotent and restartable
from the state file under the git common dir. Every repo here is a local sandbox with a
bare origin (and, for stealth, a bare tracking repo); nothing reaches a network or a
forge.
"""

from __future__ import annotations

import copy
import itertools
import json
import os
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import clear_fold_cache, effective, fold
from fr.artifacts import paths
from fr.artifacts.bookkeeping import append
from fr.artifacts.layout import MERGED, Layout, layout_for
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS
from fr.cli import app
from fr.placement import move, quiet, stealth
from fr.placement.move_tree import Source
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo, write_own
from tests.unit.stealth_repo import make_tracking

REPO = "derio-net/widgets"
EPOCH = int(time.time()) - 20 * 86400
_CLOCK = itertools.count(1)
SPEC_A = "2026-01-01-alpha"
SPEC_B = "2026-01-02-beta"
ALPHA, BETA = "features/2026-01/alpha", "features/2026-01/beta"
"""Where the features of the two specs are in a placement branch."""


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{EPOCH} +0000")
    monkeypatch.setenv("GIT_AUTHOR_DATE", f"{EPOCH} +0000")
    monkeypatch.delenv("FR_REPO_ROOT", raising=False)
    stealth.reset_caches()
    clear_fold_cache()
    yield home
    stealth.reset_caches()
    clear_fold_cache()


def tick() -> None:
    when = f"{EPOCH + next(_CLOCK) * 60} +0000"
    os.environ["GIT_COMMITTER_DATE"] = when
    os.environ["GIT_AUTHOR_DATE"] = when


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _fragment(feature: str, rows: list[dict[str, Any]], amendments: list[dict[str, Any]]) -> str:
    from fr.artifacts.registry import ARTIFACT_KINDS

    version = ARTIFACT_KINDS["acceptance-fragment"].current_version
    doc: dict[str, Any] = {
        "schema_version": version,
        "feature": feature,
        "repo": REPO,
        "rows": rows,
    }
    if amendments:
        doc["amendments"] = amendments
    return yaml.safe_dump(doc, sort_keys=False)


def _row(row_id: str) -> dict[str, Any]:
    return {
        "id": row_id,
        "capability": "widgets",
        "acceptance": f"{row_id} holds.",
        "origin": [f"spec:{SPEC_A}#R1"],
        "status": "not-implemented",
    }


def _merge(root: Path, branch: str, files: dict[str, str]) -> None:
    """Land *files* on main through *branch*, merged by a merge commit."""
    tick()
    git(root, "checkout", "-q", "-b", branch)
    for rel, text in files.items():
        _write(root, rel, text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", f"feat(x): {branch}")
    tick()
    git(root, "checkout", "-q", "main")
    git(root, "merge", "-q", "--no-ff", "-m", f"Merge {branch}", branch)
    git(root, "branch", "-q", "-D", branch)
    git(root, "push", "-q", "origin", "main")


FRAG = KIND_DIRS["acceptance-fragment"]
SPECS_ARCHIVED = KIND_DIRS["spec-archived"]
PLANS_ARCHIVED = KIND_DIRS["plan-archived"]
SPECS = KIND_DIRS["spec"]
RUNS_ARCHIVED = KIND_DIRS["run-archived"]


def repo_with_artifacts(tmp_path: Path) -> Path:
    """A repo-placement repo: feature alpha (archived spec, plan, run, a fragment with a
    row) merged first, feature beta (a live spec and a fragment amending alpha's row)
    merged after it."""
    root = make_repo(tmp_path)
    _merge(
        root,
        "feat/alpha",
        {
            f"{SPECS_ARCHIVED}/{SPEC_A}-design.md": "# alpha\n",
            f"{PLANS_ARCHIVED}/{SPEC_A}/_meta.yaml": (
                f"schema_version: 2\nplan: {SPEC_A}\nspec: {SPEC_A}-design.md\n"
            ),
            f"{RUNS_ARCHIVED}/r-alpha.yaml": "run: r-alpha\nbranch: feat/alpha\n",
            f"{FRAG}/{SPEC_A}.yaml": _fragment(SPEC_A, [_row("alpha-spins")], []),
        },
    )
    _merge(
        root,
        "feat/beta",
        {
            f"{SPECS}/{SPEC_B}-design.md": "---\nfr_schema: 3\n---\n# beta\n",
            f"{FRAG}/{SPEC_B}.yaml": _fragment(
                SPEC_B,
                [],
                [
                    {
                        "row": "alpha-spins",
                        "op": "set-status",
                        "base": 0,
                        "status": "unwired",
                        "notes": "beta moved it",
                        "why": "beta",
                    }
                ],
            ),
        },
    )
    _merge(
        root,
        "chore/config",
        {
            **CONFIG_FILES,
            ".fr/settings.yaml": PRODUCT_SETTINGS,
            ".fr/isolation-allow": "data/**\n",  # stays: the edit gate reads the product's
        },
    )
    tick()
    git(root, "checkout", "-q", "-b", "chore/exec")
    (root / ".fr/candidate-install").chmod(0o755)
    git(root, "commit", "-qam", "chore(x): candidate-install runs")
    git(root, "checkout", "-q", "main")
    git(root, "merge", "-q", "--no-ff", "-m", "Merge chore/exec", "chore/exec")
    git(root, "push", "-q", "origin", "main")
    _merge(root, "feat/gamma", GAMMA_FILES)
    git(root, "fetch", "-q", "origin")
    return root


CONFIG_FILES: dict[str, str] = {
    ".fr/ci.yaml": "# ci\ntests: local\n",
    ".fr/docs.yaml": "# docs\npages: []\n",
    ".fr/lenses.yaml": "# lenses\nlenses: {}\n",
    ".fr/triage.yaml": "# triage\nmerge_method: merge\n",
    ".fr/ops.yaml": "# ops\nops: []\n",
    ".fr/debt.yaml": "stale_days: 30\n",
    ".fr/candidate-install": "#!/bin/sh\nexit 0\n",
    ".fr/plan-config.yaml": '# plan-config\nplan:\n  filename: "YYYY-MM-DD-{name}.md"\n',
    ".fr/profiles.yaml": "# profiles\nschema_version: 3\nprofiles: {}\n",
}
"""Every `.fr/` file of the product the move carries to `fr-config` (R43a)."""
PRODUCT_SETTINGS = (
    "## the product's settings, with keys at no default (review p4-r1)\n"
    "schema: 2\n"
    "placement: repo\n"
    "forge:\n"
    "  pr_body: minimal\n"
    "triage:\n"
    "  state_repo: example/widgets-state\n"
)
"""The product's `.fr/settings.yaml`: the move carries it to `fr-config` as the switch, every
key kept and the placement switched to quiet (R43a, review p4-r1)."""
EVIDENCE = "docs/acceptance/evidence/e.txt"
DEBUG_ARCHIVED = f"{KIND_DIRS['journal-archived-debug']}/x.md"
GAMMA_FILES: dict[str, str] = {
    EVIDENCE: "evidence\n",
    DEBUG_ARCHIVED: "# x\n",
    "docs/triage/README.md": "# triage\n",
    ".changes/README.md": "# changes\n",
    f"{SPECS}/2026-01-04-gamma-design.md": "---\nfr_schema: 3\n---\n# gamma\n",
    f"{FRAG}/2026-01-04-gamma.yaml": "",  # filled by `_gamma_fragment`
}


def _gamma_fragment() -> str:
    """Two rows whose level refs name a file below each artifact tree: the evidence below
    `docs/acceptance/`, and the archived debug journal spelled below the OLD root (R43, R48)."""
    rows = []
    for row_id, ref in (
        ("gamma-evidence", f"widgets:{EVIDENCE}"),
        ("gamma-debug", f"widgets:{paths.to_old_root(DEBUG_ARCHIVED)}"),
    ):
        row = {**_row(row_id), "origin": ["spec:2026-01-04-gamma#R1"]}
        row["levels"] = {"unit": [ref]}
        row["status"] = "unwired"
        rows.append(row)
    return _fragment("2026-01-04-gamma", rows, [])


GAMMA_FILES[f"{FRAG}/2026-01-04-gamma.yaml"] = _gamma_fragment()


def _origin(root: Path) -> Path:
    return Path(git(root, "config", "--get", "remote.origin.url").strip())


def _fold_key(root: Path) -> Any:
    eff = effective(root)
    return (eff.matrix.model_dump(), eff.revisions, sorted(eff.contested))


def _run(root: Path, *args: str, **kw: Any) -> list[str]:
    lines: list[str] = []
    move.move(root, *args, emit=lines.append, **kw)
    return lines


# --- repo -> quiet --------------------------------------------------------------------


@pytest.mark.s1_open  # seeds the old form: the transition window (spec 2026-11-28-s1-followups R10)
def test_move_to_quiet_copies_verifies_switches_and_removes(tmp_path: Path) -> None:
    root = repo_with_artifacts(tmp_path)
    before = fold(root, ref="refs/remotes/origin/main", include_pending=False)
    main_before = git(root, "rev-parse", "origin/main").strip()

    out = "\n".join(_run(root, "quiet"))

    origin = _origin(root)
    listed = git(origin, "ls-tree", "-r", "--name-only", "fr").splitlines()
    assert "settings.yaml" in listed
    assert f"{ALPHA}/acceptance.yaml" in listed
    # an archived artifact is where a live one is (spec 2026-12-09-epics-off-repo R12)
    assert f"{ALPHA}/spec.md" in listed
    assert f"{ALPHA}/plans/alpha/_meta.yaml" in listed
    # a run whose cursor names no spec is a feature of its own: nobody can tell whose it is
    assert [p for p in listed if p.endswith("/run.yaml")]
    assert f"{BETA}/acceptance.yaml" in listed
    assert not [p for p in listed if "moved" in p]
    # merged: records synthesised from the default ref's history
    record = git(origin, "show", f"fr:{BETA}/after-merge/merged.yaml")
    beta_merge = git(
        root, "log", "--first-parent", "-1", "--format=%H", "origin/main", "--",
        f"{FRAG}/{SPEC_B}.yaml",
    )  # fmt: skip
    merge = beta_merge.strip()  # its head is its merge, the form that names no pull request
    assert record.startswith(f"- merged: {merge}\n  head: {merge}\n") and "landed" not in record
    # R23: each fr commit touches one feature's path, or the root settings.yaml
    for sha in git(origin, "rev-list", "fr").split():
        names = git(origin, "show", "--name-only", "--format=", sha).split()
        tops = {n.split("/")[1] if n.startswith("features/") else n for n in names}
        assert len(tops) == 1, names
    # the switch: the repo is quiet now
    assert quiet.read_switch(root) is not None
    # the destination's fold equals the source's
    clear_fold_cache()
    git(root, "checkout", "-q", "-b", "feat/after")
    after = effective(root)
    assert after.matrix.rows == before.matrix.rows
    assert after.revisions == before.revisions
    # remove: a removal branch, never a push to the default branch
    assert git(origin, "rev-parse", "main").strip() == main_before
    removal = "chore/fr-placement-move-to-quiet"
    assert git(origin, "rev-parse", "--verify", removal).strip()
    gone = git(origin, "ls-tree", "-r", "--name-only", removal).splitlines()
    assert not [p for p in gone if p.startswith((f"{ARTIFACT_ROOT}/", "docs/acceptance/"))]
    assert "git history still holds" in out
    assert "fr pr create" in out
    # the switch it moved is on fr-config (#1919)
    assert "switched: origin/fr-config:.fr/settings.yaml says placement: quiet" in out
    assert "origin/fr says" not in out
    assert not move.state_path(root).exists()


@pytest.mark.parametrize(
    ("name", "text"),
    [
        (".fr/ci.yaml", "tests: ci\n"),
        (".fr/settings.yaml", "placement: repo\nforge:\n  pr_body: minimal\n"),
    ],
)
def test_quiet_moves_configuration_without_artifacts(tmp_path: Path, name: str, text: str) -> None:
    root = make_repo(tmp_path)
    _merge(root, "feat/config", {name: text})
    assert move.move(root, "quiet") == "done"
    origin = _origin(root)
    assert git(origin, "show", f"main:{name}") == text
    assert git(origin, "show", f"fr-config:{name}") == text.replace(
        "placement: repo", "placement: quiet"
    )
    assert "placement: quiet" in git(origin, "show", "fr-config:.fr/settings.yaml")
    assert "README.md" in git(origin, "ls-tree", "--name-only", "fr").splitlines()
    removal = "chore/fr-placement-move-to-quiet"
    assert git(origin, "diff", "--name-status", "main", removal).splitlines() == [f"D\t{name}"]


def _interrupt_before(root: Path, step: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def stop(ctx: move.Ctx) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setitem(move.STEP_FUNCS, step, stop)
        with pytest.raises(KeyboardInterrupt):
            _run(root, "quiet")


@pytest.mark.parametrize("stale_ref", [False, True])
def test_a_stale_verified_checkpoint_never_publishes_the_product(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stale_ref: bool
) -> None:
    root = make_repo(tmp_path)
    _merge(root, "feat/input", {f"{SPECS}/demo.md": "# Demo\n"})
    _interrupt_before(root, "switch", monkeypatch)
    path = move.state_path(root)
    state = json.loads(path.read_text())
    actual = git(root, "rev-parse", move.move_write.KEEP_REF).strip()
    assert state["copy"] == actual and state["done"] == ["copy", "verify"]
    state["copy"] = state["source_sha"]
    path.write_text(json.dumps(state))
    if stale_ref:
        git(root, "update-ref", move.move_write.KEEP_REF, state["copy"])
    with pytest.raises(move.MoveError, match="verified copy|verify refused"):
        _run(root, "quiet")
    assert not git(_origin(root), "branch", "--list", "fr", "fr-config").strip()
    if stale_ref:
        git(root, "update-ref", move.move_write.KEEP_REF, actual)
    state["copy"] = actual
    path.write_text(json.dumps(state))
    assert move.move(root, "quiet") == "done"
    assert git(_origin(root), "show", "fr:README.md") != "x\n"


@pytest.mark.parametrize("damage", ["missing", "changed", "settings"])
def test_resuming_removal_rechecks_the_remote_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    root = make_repo(tmp_path)
    ci = ".fr/ci.yaml"
    settings = ".fr/settings.yaml"
    _merge(
        root,
        "feat/input",
        {
            f"{SPECS}/demo.md": "# Demo\n",
            ci: "tests: ci\n",
            settings: "placement: repo\ngit:\n  pr: ask\n",
        },
    )
    _interrupt_before(root, "remove", monkeypatch)
    origin = _origin(root)
    original = git(origin, "rev-parse", "fr-config").strip()
    name = settings if damage == "settings" else ci
    changed = b"placement: quiet\n" if damage == "settings" else b"tests: local\n"
    edits = {} if damage == "missing" else {name: ("100644", changed)}
    stale = move._commit_tree(root, original, [name] if not edits else [], edits, "changed", None)
    git(root, "push", "-q", str(origin), f"{stale}:refs/heads/fr-config")
    with pytest.raises(move.MoveError, match="fr-config"):
        _run(root, "quiet")
    removal = "chore/fr-placement-move-to-quiet"
    for repo in (origin, root):
        assert not git(repo, "branch", "--list", removal).strip()
    restored = git(
        root, "commit-tree", f"{original}^{{tree}}", "-p", stale, "-m", "restore"
    ).strip()
    git(root, "push", "-q", "origin", f"{restored}:refs/heads/fr-config")
    assert move.move(root, "quiet") == "done"
    assert ci not in git(origin, "ls-tree", "-r", "--name-only", removal).splitlines()


def test_a_second_move_to_the_same_placement_is_a_no_op(tmp_path: Path) -> None:
    root = repo_with_artifacts(tmp_path)
    _run(root, "quiet")
    tip = git(_origin(root), "rev-parse", "fr").strip()
    out = "\n".join(_run(root, "quiet"))
    assert "already" in out
    assert git(_origin(root), "rev-parse", "fr").strip() == tip


@pytest.mark.s1_open  # seeds the old form: the transition window (spec 2026-11-28-s1-followups R10)
@pytest.mark.parametrize("step", ["copy", "verify", "switch", "remove"])
def test_a_move_killed_after_any_step_completes_on_rerun_without_duplication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    root = repo_with_artifacts(tmp_path)
    real = move.STEP_FUNCS[step]

    def dies(ctx: Any) -> None:
        real(ctx)
        raise KeyboardInterrupt(f"killed after {step}")

    monkeypatch.setitem(move.STEP_FUNCS, step, dies)
    with pytest.raises(KeyboardInterrupt):
        _run(root, "quiet")
    monkeypatch.setitem(move.STEP_FUNCS, step, real)
    _run(root, "quiet")

    origin = _origin(root)
    subjects = git(origin, "log", "--format=%s", "fr").splitlines()
    assert len(subjects) == len(set(subjects)), subjects
    assert sum("quiet placement" in s for s in subjects) == 1
    assert quiet.read_switch(root) is not None
    assert not move.state_path(root).exists()


def test_a_push_of_the_copy_that_fails_leaves_state_a_rerun_completes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = repo_with_artifacts(tmp_path)
    real = move._push_copy
    calls = {"n": 0}

    def flaky(root_: Path, sha: str) -> None:
        calls["n"] += 1
        if calls["n"] == 1:
            raise SettingsError("origin refused the push")
        real(root_, sha)

    monkeypatch.setattr(move, "_push_copy", flaky)
    with pytest.raises(SettingsError):
        _run(root, "quiet")
    state = json.loads(move.state_path(root).read_text())
    # the copy is made and was verified, and nobody can see it: the switch is what publishes it
    assert state["to"] == "quiet" and state["done"] == ["copy", "verify"]
    assert not git(_origin(root), "branch", "--list", "fr").strip()
    assert quiet.read_switch(root) is None
    _run(root, "quiet")
    assert quiet.read_switch(root) is not None


def test_refused_while_a_workspace_has_uncommitted_work(tmp_path: Path) -> None:
    from fr.isolation.types import IsolationState, save_state

    root = repo_with_artifacts(tmp_path)
    wt = tmp_path / "ws"
    git(root, "worktree", "add", "-q", "-b", "feat/busy", str(wt))
    save_state(
        IsolationState(
            repo_root=root, branch="feat/busy", worktree=wt, profile="host", created_at="x"
        )
    )
    (wt / "README.md").write_text("half-typed\n")
    with pytest.raises(move.MoveError) as e:
        _run(root, "quiet")
    assert str(wt) in str(e.value)
    assert "uncommitted" in str(e.value)
    assert not git(_origin(root), "branch", "--list", "fr").strip()


def test_the_cli_refuses_with_exit_2_naming_the_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.isolation.types import IsolationState, save_state

    root = repo_with_artifacts(tmp_path)
    wt = tmp_path / "ws"
    git(root, "worktree", "add", "-q", "-b", "feat/busy", str(wt))
    save_state(
        IsolationState(
            repo_root=root, branch="feat/busy", worktree=wt, profile="host", created_at="x"
        )
    )
    (wt / "new.txt").write_text("x\n")
    monkeypatch.chdir(root)
    result = CliRunner().invoke(app, ["placement", "move", "--to", "quiet"])
    assert result.exit_code == 2, result.output
    assert str(wt) in result.output


def test_a_different_move_refuses_while_one_is_in_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = repo_with_artifacts(tmp_path)
    real = move.STEP_FUNCS["copy"]

    def dies(ctx: Any) -> None:
        real(ctx)
        raise KeyboardInterrupt

    monkeypatch.setitem(move.STEP_FUNCS, "copy", dies)
    with pytest.raises(KeyboardInterrupt):
        _run(root, "quiet")
    monkeypatch.setitem(move.STEP_FUNCS, "copy", real)
    bare = make_tracking(tmp_path)
    with pytest.raises(move.MoveError, match="in progress"):
        _run(root, "stealth", tracking=f"{bare}@main")


def break_copy(
    monkeypatch: pytest.MonkeyPatch, edit: Callable[[Path], None], made: str = "of_repo"
) -> None:
    """Every copy the move builds is changed by *edit*, given a checkout of it: what the move
    itself asks of its copy is then all that stands between the fault and the switch."""
    from fr.placement import move_write

    real = getattr(move_write, made)

    def broken(place: move_write.Place, *args: Any) -> move_write.Written:
        out = real(place, *args)
        with tempfile.TemporaryDirectory() as tmp:
            at = Path(tmp) / "copy"
            git(place.repo, "worktree", "add", "-q", "--detach", str(at), out.sha)
            edit(at / place.base if place.base else at)
            git(at, "add", "-A")
            git(at, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                "commit", "-q", "--amend", "--no-edit")  # fmt: skip
            sha = git(at, "rev-parse", "HEAD").strip()
            git(place.repo, "worktree", "remove", "--force", str(at))
        return move_write.Written(sha, out.joined)

    monkeypatch.setattr(move_write, made, broken)


def misread(monkeypatch: pytest.MonkeyPatch, edit: Callable[[Source], None]) -> None:
    """The move makes its copy from a source that *edit* changed, as if it had read it so."""
    from fr.placement import move_write

    real = move_write.of_repo

    def broken(place: move_write.Place, source: Source, *args: Any) -> move_write.Written:
        wrong = copy.deepcopy(source)
        edit(wrong)
        return real(place, wrong, *args)

    monkeypatch.setattr(move_write, "of_repo", broken)


def _rows_misread(source: Source) -> None:
    for part in source.parts:
        for rel, (mode, data) in part.files.items():
            if rel == f"{FRAG}/{SPEC_A}.yaml":
                text = data.decode().replace("capability: widgets", "capability: other")
                part.files[rel] = mode, text.encode()


def _other_status(at: Path) -> None:
    rows = at / ALPHA / "acceptance.yaml"
    rows.write_text(rows.read_text().replace("status: not-implemented", "status: unwired"))


def test_verify_refuses_a_destination_whose_fold_differs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = repo_with_artifacts(tmp_path)
    misread(monkeypatch, _rows_misread)
    with pytest.raises(move.MoveError, match="row alpha-spins: capability"):
        _run(root, "quiet")
    assert quiet.read_switch(root) is None  # never switched


# --- quiet -> repo --------------------------------------------------------------------


def _land(root: Path, branch: str) -> None:
    """Merge origin's *branch* into main (a PR merge), and push."""
    tick()
    git(root, "fetch", "-q", "origin")
    git(root, "merge", "-q", "--no-ff", "-m", f"Merge {branch}", f"origin/{branch}")
    git(root, "push", "-q", "origin", "main")
    git(root, "fetch", "-q", "origin")


@pytest.mark.s1_open  # seeds the old form: the transition window (spec 2026-11-28-s1-followups R10)
def test_move_back_to_repo_copies_through_a_branch_and_switches_by_a_new_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.config import change

    opened: list[str] = []
    monkeypatch.setattr(
        change,
        "open_pr",
        lambda product, remote, head, base, title, body: opened.append(head) or "u",
    )
    root = repo_with_artifacts(tmp_path)
    before = fold(root, ref="refs/remotes/origin/main", include_pending=False)
    _run(root, "quiet")
    _land(root, "chore/fr-placement-move-to-quiet")
    origin = _origin(root)
    fr_tip = git(origin, "rev-parse", "fr").strip()

    out = "\n".join(_run(root, "repo"))
    assert "paused" in out and "fr pr create" in out
    assert quiet.read_switch(root) is not None  # not switched before the copy merged

    _land(root, "chore/fr-placement-move-to-repo")
    # spec §B (decision p2-config-changes-by-pr): the switch on fr-config changes by review
    out = "\n".join(_run(root, "repo"))
    assert "paused" in out and opened and opened[0].startswith("fr-config-change/")
    assert quiet.read_switch(root) is not None  # not switched before the PR merged
    git(origin, "update-ref", "refs/heads/fr-config", git(origin, "rev-parse", opened[0]).strip())
    git(root, "fetch", "-q", "origin", "+refs/heads/fr-config:refs/remotes/origin/fr-config")
    tip = git(root, "rev-parse", "refs/remotes/origin/fr-config").strip()
    quiet.sync_legacy(root, expect=tip)  # the operator's `fr settings sync --yes --expect`
    out = "\n".join(_run(root, "repo"))
    assert quiet.read_switch(root) is None
    assert "switched: origin/fr-config:.fr/settings.yaml says placement: repo" in out
    assert "origin/fr says" not in out
    new_tip = git(origin, "rev-parse", "fr").strip()
    assert git(origin, "merge-base", "--is-ancestor", fr_tip, new_tip) == ""  # never forced
    assert "placement: repo" in git(origin, "show", "fr:settings.yaml").splitlines()
    clear_fold_cache()
    after = fold(root, ref="refs/remotes/origin/main", include_pending=False)
    assert after.matrix.rows == before.matrix.rows
    assert after.revisions == before.revisions
    assert not move.state_path(root).exists()


# --- repo -> stealth ------------------------------------------------------------------


def test_move_to_stealth_puts_every_feature_in_the_tracking_repo_and_nothing_fr_on_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_placement_move_push_gate import FakePrompt

    prompt = FakePrompt()  # a move into stealth asks before its removal push (#1770)
    monkeypatch.setattr(move, "_prompt", lambda: prompt)
    root = repo_with_artifacts(tmp_path)
    bare = make_tracking(tmp_path)
    main_before = git(root, "rev-parse", "origin/main").strip()
    out = "\n".join(_run(root, "stealth", tracking=f"{bare}@main"))
    assert len(prompt.asked) == 1 and "git.push: ask" in prompt.asked[0]

    listed = git(bare, "ls-tree", "-r", "--name-only", "main").splitlines()
    target = stealth.target_dir(root)
    assert f"{target}/{ALPHA}/acceptance.yaml" in listed
    assert f"{target}/{BETA}/after-merge/merged.yaml" in listed
    assert not [p for p in listed if "moved" in p]
    origin = _origin(root)
    assert git(origin, "rev-parse", "main").strip() == main_before
    assert not git(origin, "branch", "--list", "fr").strip()  # no fr branch on the target
    assert "fr isolation up --stealth" in out
    assert "git history still holds" in out


def test_move_to_stealth_refuses_a_tracking_repo_more_visible_than_the_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = repo_with_artifacts(tmp_path)
    bare = make_tracking(tmp_path)
    monkeypatch.setattr(
        stealth,
        "visibility",
        lambda repo, checkout=None: "public" if repo == str(bare) else "private",
    )
    with pytest.raises(SettingsError, match="more visible"):
        _run(root, "stealth", tracking=f"{bare}@main")
    assert not git(bare, "ls-tree", "-r", "--name-only", "main").count("features/")


def test_stealth_needs_a_tracking_ref(tmp_path: Path) -> None:
    root = repo_with_artifacts(tmp_path)
    with pytest.raises(move.MoveError, match="--tracking"):
        _run(root, "stealth")


# --- --run: one stealth run -----------------------------------------------------------


def test_run_moves_one_stealth_run_into_the_repo_placement(tmp_path: Path) -> None:
    from fr.artifacts.paths import space_for
    from fr.isolation.hostworktree import HostWorktreeTarget
    from fr.isolation.marker import marker_at

    root = make_repo(tmp_path)
    bare = make_tracking(tmp_path)
    state = HostWorktreeTarget(root).up(
        profile=None, branch="feat/s", stealth=stealth.parse_ref(f"{bare}@main")
    )
    ws = state.worktree
    target = stealth.target_dir(ws)
    tracking = stealth.tracking_root(space_for(ws))
    here = write_own(ws, {"runs/s/run.yaml": "run: r-s\nbranch: feat/s\n"})
    git(tracking, "push", "-q", "origin", "HEAD:main")
    feature = here.relative_to(tracking).as_posix()
    assert feature.startswith(f"{target}/features/")
    assert f"{feature}/runs/s/run.yaml" in git(bare, "ls-tree", "-r", "--name-only", "main")

    (run,) = layout_for(ws).held("run")  # the id fr gives it, which is how it is asked for

    _run(ws, "repo", run=run)

    assert (ws / KIND_DIRS["run"] / f"{run}.yaml").read_text() == "run: r-s\nbranch: feat/s\n"
    assert git(ws, "status", "--porcelain").strip() == ""
    assert f"{KIND_DIRS['run']}/{run}.yaml" in git(ws, "show", "--name-only", "--format=", "HEAD")
    assert (marker_at(ws) or {}).get("placement") == "repo"
    assert space_for(ws).placement == "repo"
    listed = git(bare, "ls-tree", "-r", "--name-only", "main")
    assert f"{feature}/" not in listed
    assert not move.state_path(ws).exists()


def test_run_refuses_outside_a_stealth_workspace(tmp_path: Path) -> None:
    root = repo_with_artifacts(tmp_path)
    with pytest.raises(move.MoveError, match="stealth workspace"):
        _run(root, "repo", run="r-x")


# --- security: a crafted branch never names a path outside its feature root ------------


@pytest.mark.parametrize("branch", ["..", "../../escape", "a/../../b", "a\\\\b", "-x", ".hidden"])
def test_checked_feature_id_refuses_an_unsafe_branch(branch: str) -> None:
    from fr.artifacts.paths import checked_feature_id

    with pytest.raises(SettingsError, match="cannot name a feature root"):
        checked_feature_id(branch)


def test_checked_feature_id_takes_an_ordinary_branch() -> None:
    from fr.artifacts.paths import checked_feature_id

    assert checked_feature_id("feat/a-b_c.1") == "feat__a-b_c.1"


def _crafted(tmp_path: Path, branch: str) -> Path:
    root = repo_with_artifacts(tmp_path)
    _merge(root, "feat/evil", {f"{KIND_DIRS['run-archived']}/r-evil.yaml":
                               f"run: r-evil\nbranch: '{branch}'\n"})  # fmt: skip
    git(root, "fetch", "-q", "origin")
    return root


def _snapshot(*tops: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for top in tops:
        for p in sorted(top.rglob("*")) if top.exists() else []:
            if p.is_file() and ".git" not in p.relative_to(top).parts:
                out[str(p)] = p.read_bytes()
    return out


@pytest.mark.parametrize("branch", ["../../escape", ".."])
def test_a_cursor_with_a_crafted_branch_is_refused_and_nothing_is_written(
    tmp_path: Path, branch: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _crafted(tmp_path, branch)
    before = _snapshot(tmp_path)
    monkeypatch.chdir(root)
    result = CliRunner().invoke(app, ["placement", "move", "--to", "quiet"])
    assert result.exit_code == 2, result.output
    assert branch in result.output and "cannot name a feature root" in result.output
    assert not git(_origin(root), "branch", "--list", "fr").strip()
    assert git(root, "branch", "--list", "fr").strip() == ""
    after = {k: v for k, v in _snapshot(tmp_path).items() if move.STATE_NAME not in k}
    assert after == before


def test_a_crafted_branch_never_reaches_the_tracking_repo(tmp_path: Path) -> None:
    root = _crafted(tmp_path, "../../escape")
    bare = make_tracking(tmp_path)
    tip = git(bare, "rev-parse", "main").strip()
    with pytest.raises(move.MoveError, match="cannot name a feature root"):
        _run(root, "stealth", tracking=f"{bare}@main")
    assert git(bare, "rev-parse", "main").strip() == tip
    assert not (tmp_path / "escape").exists()


def test_inside_refuses_a_path_leaving_its_feature_root(tmp_path: Path) -> None:
    base = tmp_path / "features" / "f"
    base.mkdir(parents=True)
    for rel in ("../g/x", "/etc/passwd", ""):
        with pytest.raises(move.MoveError):
            move.inside(base, rel)
    assert move.inside(base, "docs/x.md") == base / "docs/x.md"


# --- security: links are never followed --------------------------------------------------


def test_a_symlinked_fragment_is_refused_and_its_target_reaches_no_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = repo_with_artifacts(tmp_path)
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET-KEY-MATERIAL\n")
    tick()
    link = root / FRAG / "2026-01-03-gamma.yaml"
    link.symlink_to(secret)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "feat(x): a link")
    git(root, "push", "-q", "origin", "main")
    git(root, "fetch", "-q", "origin")
    monkeypatch.chdir(root)
    result = CliRunner().invoke(app, ["placement", "move", "--to", "quiet"])
    assert result.exit_code == 2, result.output
    assert f"{FRAG}/2026-01-03-gamma.yaml" in result.output and "symlink" in result.output
    origin = _origin(root)
    assert not git(origin, "branch", "--list", "fr").strip()
    assert "TOP-SECRET" not in git(origin, "log", "--all", "-p", "--format=")
    assert not quiet.worktree_path(root).exists()


def test_inside_refuses_a_symlinked_directory_on_the_way(tmp_path: Path) -> None:
    base = tmp_path / "ws"
    base.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (base / "docs").symlink_to(outside, target_is_directory=True)
    with pytest.raises(move.MoveError, match="symlink"):
        move.inside(base, "docs/acceptance/x.yaml")
    assert list(outside.iterdir()) == []


# --- the cut-over move (spec 2026-12-09-quiet-cutover R43, R43a) -------------------------


def _tree(repo: Path, ref: str) -> dict[str, tuple[str, str]]:
    """path -> (mode, blob) of every file at *ref* in *repo*."""
    out: dict[str, tuple[str, str]] = {}
    for line in git(repo, "ls-tree", "-r", "--full-tree", ref).splitlines():
        meta, _, name = line.partition("\t")
        mode, _, blob = meta.split()
        out[name] = (mode, blob)
    return out


def _no_pr(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    from fr.config import change

    opened: list[tuple[Any, ...]] = []
    monkeypatch.setattr(change, "open_pr", lambda *a: opened.append(a) or "https://pr.invalid/1")
    return opened


def test_the_move_creates_fr_config_in_one_orphan_commit_holding_every_configuration_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.config import transition

    monkeypatch.setattr(transition, "refusing", lambda: True)  # no old copy on `fr`
    opened = _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    _run(root, "quiet")

    origin = _origin(root)
    commits = git(origin, "rev-list", "fr-config").split()
    assert len(commits) == 1
    assert git(origin, "rev-list", "--parents", "-1", "fr-config").split() == commits  # orphan
    config = _tree(origin, "fr-config")
    assert set(config) == {".fr/settings.yaml", *CONFIG_FILES}
    switch = git(origin, "show", "fr-config:.fr/settings.yaml")
    assert switch == PRODUCT_SETTINGS.replace("placement: repo", "placement: quiet")
    for rel, text in CONFIG_FILES.items():
        assert git(origin, "show", f"fr-config:{rel}") == text, rel
    assert config[".fr/candidate-install"][0] == "100755"
    assert config[".fr/ci.yaml"][0] == "100644"
    assert not opened  # no pull request: the branch had no rule yet
    assert not git(origin, "branch", "--list", "fr-config-change/*").strip()
    assert "settings.yaml" not in git(origin, "ls-tree", "--name-only", "fr").split()
    assert quiet.read_switch(root) is not None


def test_a_move_whose_verify_refuses_creates_no_fr_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = repo_with_artifacts(tmp_path)
    break_copy(monkeypatch, _other_status)
    with pytest.raises(move.MoveError, match="verify refused"):
        _run(root, "quiet")
    assert not git(_origin(root), "branch", "--list", "fr-config").strip()
    assert quiet.read_switch(root) is None  # still repo


def test_an_existing_fr_config_with_other_bytes_pauses_the_move_on_one_change_pr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened = _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    seeded = {
        **CONFIG_FILES,
        ".fr/ci.yaml": "# ci\ntests: ci\n",
        ".fr/settings.yaml": PRODUCT_SETTINGS,  # a switch saying repo: only the switch differs
    }
    quiet.create_config_branch(
        root, seeded, "chore(fr): seed", executable={".fr/candidate-install"}
    )

    out = "\n".join(_run(root, "quiet"))

    assert "paused" in out
    assert len(opened) == 1
    branches = git(_origin(root), "branch", "--list", "fr-config-change/*").split()
    assert len(branches) == 1
    assert git(_origin(root), "show", f"{branches[0]}:.fr/ci.yaml") == CONFIG_FILES[".fr/ci.yaml"]
    assert quiet.read_switch(root) is None  # not switched while the change waits


def _seed_foreign(root: Path, settings: str = PRODUCT_SETTINGS) -> dict[str, str]:
    """An existing `fr-config` holding files the product does not (l-security-r2)."""
    extra = {
        ".fr/workflows/fr-goal.yaml": "# planted\nname: fr-goal\n",
        ".fr/verifications/x.yaml": "# planted\n",
    }
    quiet.create_config_branch(
        root,
        {**CONFIG_FILES, ".fr/settings.yaml": settings, **extra},
        "chore(fr): seed",
        executable={".fr/candidate-install"},
    )
    return extra


def _config_tip(root: Path) -> str:
    return git(_origin(root), "rev-parse", "fr-config").strip()


def _push_to_config(root: Path, tmp_path: Path, rel: str, text: str) -> None:
    """Someone pushes *rel* to the unprotected `fr-config`."""
    clone = tmp_path / "pusher"
    git(tmp_path, "clone", "-q", "-b", "fr-config", str(_origin(root)), str(clone))
    (clone / rel).parent.mkdir(parents=True, exist_ok=True)
    (clone / rel).write_text(text)
    git(clone, "add", rel)
    git(clone, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit", "-qm", "push")
    git(clone, "push", "-q", "origin", "fr-config")


def test_an_existing_fr_config_holding_files_the_product_lacks_refuses_the_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened = _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    extra = _seed_foreign(root)
    fr_before = git(_origin(root), "branch", "--list", "fr").strip()

    with pytest.raises(move.MoveError, match="--keep-config-from-branch") as e:
        _run(root, "quiet")

    for rel in extra:
        assert rel in str(e.value)
    assert not opened
    assert quiet.read_switch(root) is None  # nothing switched
    assert git(_origin(root), "branch", "--list", "fr").strip() == fr_before  # nothing copied
    assert not move.state_path(root).exists()  # refused before any state was recorded


def test_keep_config_from_branch_carries_on_over_files_the_operator_reviewed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    extra = _seed_foreign(root)

    out = "\n".join(_run(root, "quiet", keep_config_from_branch=_config_tip(root)))

    for rel in extra:
        assert out.count(rel) == 2  # named as kept at the start and again at the carry
    assert "paused" in out  # on the switch's change PR, as without extra files


def test_keep_config_from_branch_names_the_reviewed_tip_or_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    _seed_foreign(root)
    tip = _config_tip(root)

    with pytest.raises(move.MoveError) as e:
        _run(root, "quiet", keep_config_from_branch="c" * 40)

    assert "c" * 40 in str(e.value) and tip in str(e.value)
    assert not move.state_path(root).exists()


def test_a_file_pushed_to_fr_config_after_the_review_refuses_the_resumed_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    _seed_foreign(root)
    reviewed = _config_tip(root)
    assert "paused" in "\n".join(_run(root, "quiet", keep_config_from_branch=reviewed))
    _push_to_config(root, tmp_path, ".fr/workflows/later.yaml", "# later\n")

    with pytest.raises(move.MoveError) as e:
        _run(root, "quiet", keep_config_from_branch=reviewed)

    msg = str(e.value)
    assert ".fr/workflows/later.yaml" in msg
    assert reviewed in msg and _config_tip(root) in msg
    assert quiet.read_switch(root) is None


def test_a_settings_file_on_fr_config_unlike_the_switch_is_foreign(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    _seed_foreign(root, settings=PRODUCT_SETTINGS.replace("widgets-state", "planted-state"))

    with pytest.raises(move.MoveError) as e:
        _run(root, "quiet")

    assert ".fr/settings.yaml" in str(e.value)


def test_the_cli_refuses_then_keeps_with_keep_config_from_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    extra = _seed_foreign(root)
    monkeypatch.chdir(root)

    refused = CliRunner().invoke(app, ["placement", "move", "--to", "quiet"])
    assert refused.exit_code == 2, refused.output
    assert "--keep-config-from-branch" in refused.output
    assert all(rel in refused.output for rel in extra)

    kept = CliRunner().invoke(
        app,
        ["placement", "move", "--to", "quiet", "--keep-config-from-branch", _config_tip(root)],
    )
    assert "kept on fr-config" in kept.output, kept.output


def _carried(repo: Path, rel: str, blob: str) -> str:
    """The blob the move writes for *rel*: what the migration runner leaves of that file
    alone at its live path, which is the same blob when it is current or cannot be
    migrated (operator decision 2026-12-10: the move migrates what it copies)."""
    import tempfile

    from fr.artifacts import run_migrations
    from fr.placement.move_paths import live_path

    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp)
        git(top, "init", "-q")
        old = f"{paths.OLD_ARTIFACT_ROOT}/"
        at = f"{paths.ARTIFACT_ROOT}/{rel[len(old) :]}" if rel.startswith(old) else rel
        dest = top / live_path(at)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(
            subprocess.run(
                ["git", "cat-file", "-p", blob], cwd=repo, capture_output=True, check=True
            ).stdout
        )
        run_migrations(top, dry_run=False)
        return git(top, "hash-object", str(dest)).strip()


def test_artifacts_arrive_below_docs_fr_and_the_removal_deletes_only_what_the_move_carried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement.move_paths import live_path

    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    main = _tree(root, "origin/main")
    _run(root, "quiet")

    origin = _origin(root)
    on_fr = _tree(origin, "fr")
    layout = layout_for(root, read_only=True)
    places = set()
    for rel, (_, blob) in main.items():
        if not paths.placement_bound(rel):
            continue
        # where the file's own path, with its old names, is found now
        there = layout.name_of(layout.emitted(live_path(rel)))
        assert on_fr[there][1] == _carried(root, rel, blob), rel
        assert there not in places, rel
        places.add(there)
    assert "features/2026-01/gamma/evidence/e.txt" in places  # beside the rows that cite it

    removal = _tree(origin, "chore/fr-placement-move-to-quiet")
    removed = set(main) - set(removal)
    assert removed == {p for p in main if paths.placement_bound(p)} | {
        *CONFIG_FILES,
        ".fr/settings.yaml",
    }
    assert ".fr/isolation-allow" in removal  # the edit gate reads it in the product
    assert not set(removal) - set(main)  # it adds nothing
    assert "docs/triage/README.md" in removal and ".changes/README.md" in removal

    git(root, "checkout", "-q", "-b", "check", "origin/chore/fr-placement-move-to-quiet")
    clear_fold_cache()
    monkeypatch.chdir(root)
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    result = CliRunner().invoke(app, ["acceptance", "check", "--no-fetch"])
    assert result.exit_code == 0, result.output


def test_a_repo_still_on_the_old_root_moves_below_docs_fr(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    spec = paths.to_old_root(f"{SPECS_ARCHIVED}/{SPEC_A}-design.md")
    meta = paths.to_old_root(f"{PLANS_ARCHIVED}/{SPEC_A}/_meta.yaml")
    assert spec is not None and meta is not None
    _merge(
        root,
        "feat/alpha",
        {
            spec: "# alpha\n",
            meta: f"schema_version: 2\nplan: {SPEC_A}\nspec: {SPEC_A}-design.md\n",
            f"{FRAG}/{SPEC_A}.yaml": _fragment(SPEC_A, [_row("alpha-spins")], []),
        },
    )
    git(root, "fetch", "-q", "origin")
    main = _tree(root, "origin/main")
    _run(root, "quiet")

    on_fr = _tree(_origin(root), "fr")
    assert on_fr[f"{ALPHA}/spec.md"][1] == _carried(root, spec, main[spec][1])
    moved_meta = on_fr[f"{ALPHA}/plans/alpha/_meta.yaml"][1]
    assert moved_meta == _carried(root, meta, main[meta][1])
    assert not [p for p in on_fr if f"/{paths.OLD_ARTIFACT_ROOT}/" in p]
    removal = _tree(_origin(root), "chore/fr-placement-move-to-quiet")
    assert not [p for p in removal if paths.placement_bound(p)]


def test_the_move_lists_every_branch_that_carries_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    old = paths.to_old_root(f"{SPECS}/2026-02-02-two-design.md")
    assert old is not None
    for branch, rel in (
        ("feat/one", f"{SPECS}/2026-02-01-one-design.md"),
        ("feat/two", old),
        ("feat/clean", "src/app.py"),
    ):
        tick()
        git(root, "checkout", "-q", "-b", branch, "main")
        _write(root, rel, "x\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", f"feat(x): {branch}")
        git(root, "push", "-q", "origin", branch)
        git(root, "checkout", "-q", "main")
    git(root, "fetch", "-q", "origin")

    out = _run(root, "quiet")

    carried = [line for line in out if "fr placement migrate-branch" in line]
    assert any("feat/one" in line for line in carried), out
    assert any("feat/two" in line for line in carried), out
    assert not any("feat/clean" in line for line in out)


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("schema: 2\nplacement: repo\n", "schema: 2\nplacement: quiet\n"),
        ("#placement: repo\nschema: 2\n", "placement: quiet\nschema: 2\n"),
        ("schema: 2\n", "schema: 2\nplacement: quiet\n"),
        ("schema: 2", "schema: 2\nplacement: quiet\n"),
    ],
)
def test_the_carried_switch_keeps_every_key_and_says_quiet(text: str, want: str) -> None:
    assert move.carried_switch(text) == want


def test_a_product_settings_the_quiet_switch_refuses_stops_the_move() -> None:
    with pytest.raises(move.MoveError, match="report_comment"):
        move.carried_switch("forge:\n  report_comment: on\n")


def _holder(layout: Layout, spec: str) -> str:
    """The feature that holds *spec*."""
    home = layout.home_of(layout.path("spec", spec))
    assert home is not None
    return home.feature


def test_a_moved_feature_that_was_not_closed_out_is_merged_but_not_archived(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The move's `merged:` record orders a feature for the fold; under quiet a record is
    also what "archived" means (R25). A feature whose artifacts were live on the default
    branch (merged, never archived) keeps owing its archive after the move, so its record
    says it was written by the move (rehearse-cutover: 15 archivable plans vanished from
    fr debt)."""
    from fr.placement.merged import merged_features, read_records

    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    _run(root, "quiet")
    layout = layout_for(root, read_only=True)
    view = merged_features(layout, root)
    a, b = _holder(layout, SPEC_A), _holder(layout, SPEC_B)
    alpha, beta = view.get(a), view.get(b)
    assert alpha is not None and beta is not None
    assert alpha.cached  # every artifact came from implemented/: closed out
    assert not beta.cached  # a live spec: merged, its archive still owed
    records, _ = read_records(layout.bookkeeping(b).merge_records)
    assert [r.moved for r in records] == [True]
    assert not [n for n in view.notices if b in n]  # no "ignored" notice


def test_moved_features_are_judged_from_the_first_parent_line_without_git_ancestry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A moved feature's head and base are first-parent commits of the default ref, where
    ancestry is index order: judging them must not ask git once per feature (rehearse-
    cutover: ~25,000 git calls over ~600 roots made one `fr debt` take six minutes), and the
    answer must equal git's."""
    from fr.placement import merged

    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    _run(root, "quiet")
    space = layout_for(root, read_only=True)

    def view_key(v: merged.MergedView) -> list[tuple[str, str, int, bool]]:
        return [(f.feature, f.sha, f.position, f.cached) for f in v.features]

    asked: list[tuple[str, str]] = []
    real = merged._Git.is_ancestor

    def counted(self: merged._Git, a: str, b: str) -> bool:
        asked.append((a, b))
        return real(self, a, b)

    resolved: list[str] = []
    real_commit = merged._Git.commit

    def counted_commit(self: merged._Git, rev: str) -> str | None:
        resolved.append(rev)
        return real_commit(self, rev)

    monkeypatch.setattr(merged._Git, "is_ancestor", counted)
    monkeypatch.setattr(merged._Git, "commit", counted_commit)
    fast = merged.merged_features(space, root)
    assert fast.features and not asked
    assert not [r for r in resolved if r.startswith(("refs/heads/", "refs/remotes/origin/feat"))]

    monkeypatch.setattr(merged._Line, "own", lambda self, sha, base: real(
        self.git, sha, self.ref) and not real(self.git, sha, base))  # fmt: skip
    monkeypatch.setattr(merged._Line, "commit", lambda self, rev: self.git.commit(rev))
    slow = merged.merged_features(space, root)
    assert view_key(fast) == view_key(slow)


def test_one_command_judges_the_moved_features_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`fr debt` asks for the merged view twice (the acceptance fold, the plan sweep);
    the second ask is answered from the first, and a `merged:` record written between
    two asks is read, never a stale answer (rehearse-cutover)."""
    from fr.placement import merged

    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    _run(root, "quiet")
    space = layout_for(root, read_only=True)
    beta_id = _holder(space, SPEC_B)
    merged._VIEWS.clear()
    first = merged.merged_features(space, root)

    judged: list[str] = []
    real = merged._Judge.__call__

    def counted(self: merged._Judge, feature: Any, records: Path) -> Any:
        judged.append(feature.id)
        return real(self, feature, records)

    monkeypatch.setattr(merged._Judge, "__call__", counted)
    assert merged.merged_features(space, root) is first
    assert not judged

    beta = first.get(beta_id)
    assert beta is not None and not beta.cached
    records = space.after_merge(beta.feature, MERGED)  # as `fr archive --branch` wrote it
    append(records, merged.record_text(beta.sha, **merged.proof(beta)))
    # a layout is one reading
    again = merged.merged_features(layout_for(root, read_only=True), root)
    assert judged and again is not first
    after = again.get(beta_id)
    assert after is not None and after.cached


def _phase(tag: str, done: bool) -> str:
    at = "'2026-01-01'" if done else "null"
    return (
        f"schema_version: 2\nphase:\n  number: 1\n  title: T\n  tag: {tag}\n"
        f"tasks: []\nstate:\n  steps: {{}}\n  completion:\n    at: {at}\n"
    )


def _plan_files(rel_dir: str, name: str, spec: str, phase: str) -> dict[str, str]:
    return {
        f"{rel_dir}/{name}/_meta.yaml": (
            f"schema_version: 2\nplan: {name}\nspec: {spec}\ntarget_repo: {REPO}\n"
            "fr_version: '>=1.0.0'\ncreated: '2026-01-04'\n"
        ),
        f"{rel_dir}/{name}/01.yaml": phase,
    }


def test_a_moved_features_archived_and_unbuilt_plans_owe_no_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A feature the move finds merged but not closed out owes its archive, but under
    `repo` neither a plan it carried from the archive nor a plan whose agentic phase never
    landed was archivable; after the move they are neither, and a complete live plan of the
    same feature still is (rehearse-cutover: hermes-agent-compat, run-state-ci-cost and two
    unbuilt epic plans appeared in fr debt after the move)."""
    from fr.archive import MergeEvidence
    from fr.closeout import plan_sweep
    from fr.placement.merged import merged_features, read_records

    _no_pr(monkeypatch)
    root = repo_with_artifacts(tmp_path)
    spec = "2026-01-04-delta"
    plans, plans_archived = KIND_DIRS["plan"], PLANS_ARCHIVED
    _merge(
        root,
        "feat/delta",
        {
            f"{SPECS}/{spec}-design.md": "---\nfr_schema: 3\n---\n# delta\n",
            **_plan_files(
                plans_archived, f"{spec}-old", f"{spec}-design.md", _phase("agentic", True)
            ),
            **_plan_files(plans, f"{spec}-done", f"{spec}-design.md", _phase("agentic", True)),
            **_plan_files(plans, f"{spec}-unbuilt", f"{spec}-design.md", _phase("agentic", False)),
        },
    )
    git(root, "fetch", "-q", "origin")
    _run(root, "quiet")

    layout = layout_for(root, read_only=True)
    feature = merged_features(layout, root).get(_holder(layout, spec))
    assert feature is not None and not feature.cached
    assert feature.moved_archived == (f"{spec}-old",)
    records, _ = read_records(layout.bookkeeping(feature.feature).merge_records)
    assert records[-1].archived == (f"{spec}-old",)

    sweep = plan_sweep(
        root, MergeEvidence(None, None, False, None, {}, frozenset(), frozenset(), frozenset())
    )
    assert f"{spec}-done" in sweep.archivable
    assert f"{spec}-old" not in sweep.archivable
    assert f"{spec}-unbuilt" not in sweep.archivable
    assert f"{spec}-unbuilt" not in [n for n, _ in sweep.merged_manual_open]
    assert f"{spec}-unbuilt" in sweep.in_progress
