"""A spec that waits for its work, filed by the first move with a merge record it never had (spec
2026-12-12-fr-branch-layout R7, R16; plan decision p6-never-started-spec-has-no-branch): the
conversion gives it no branch, and its rows stay merged."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest
import yaml
from fr.acceptance.fold import effective
from fr.artifacts.feature_kind import parse_feature
from fr.placement.convert import Built, build
from fr.placement.join import JoinedFeature

from tests.unit import old_branch as old
from tests.unit.old_branch import ACC, DAY, FR, T0, amendment, git
from tests.unit.stealth_repo import approved_asks, stealth_home
from tests.unit.test_feature_ownership import PHASE, Shop, quiet

__all__ = ["approved_asks", "quiet", "stealth_home"]

pytestmark = pytest.mark.usefixtures("approved_asks")

N, PLAN = "2026-12-09-waits", "2026-12-07-waits"
AT = f"features/moved__{N}"
ID, HERE = "2026-12-waits", "features/2026-12/waits"
META = (
    f"schema_version: 2\nplan: {PLAN}\nspec: {FR}/specs/{N}-design.md\n"
    "target_repo: derio-net/widget\nfr_version: '>=3.0.0'\ncreated: '2026-12-07'\n"
)


def waits(merged: str, before: str) -> dict[str, str]:
    """What the move wrote for a spec with its plan and rows: the commit *merged* that brought
    the files to the product, and *before*, the one it was made on."""
    at = AT
    rows = old.rows("w1", "w2", feature=N).replace("walk-owed", "not-implemented")
    return {
        f"{at}/OWNER": f"moved/{N}\n",
        f"{at}/BASE": f"{before}\n",
        f"{at}/HEADS": f"{merged}\n",
        f"{at}/merged.yaml": f"- merged: {merged}\n  head: {merged}\n  moved: true\n",
        f"{at}/{FR}/specs/{N}-design.md": "---\nfr_schema: 3\n---\n# Waits\n",
        f"{at}/{FR}/journals/specs/{N}.md": old.journal(N, "why", scope="spec"),
        f"{at}/{FR}/plans/{PLAN}/_meta.yaml": META,
        f"{at}/{FR}/plans/{PLAN}/_prose.md": "# Waits\n",
        f"{at}/{FR}/plans/{PLAN}/01.yaml": PHASE,
        f"{at}/{ACC}/features/{N}.yaml": rows.replace("origin: []", f"origin: ['spec:{N}#R1']"),
    }


def converted(
    tmp_path: Path,
    change: Callable[[dict[str, str]], Mapping[str, str | None]],
    later: Mapping[str, str | None] | None = None,
) -> tuple[Built, JoinedFeature]:
    repo = tmp_path / "work"
    before, _, merged = old.product(repo, {"feat/other": T0})["feat/other"]
    files = waits(merged, before)
    files |= {k: v for k, v in change(files).items() if v is not None}
    changes: list[old.Change] = [(T0, files)]
    if later:
        changes.append((T0 + DAY, later))
    tip = old.commits(repo, "refs/heads/fr", changes)
    made = build(repo, tip, product=repo, default_branch="main")
    (one,) = [f for f in made.joined.features if f"moved__{N}" in f.file.formerly.features]
    return made, one


def test_nobody_ever_worked_on_it(tmp_path: Path) -> None:
    made, one = converted(tmp_path, lambda _: {})
    assert (made.joined.never_started, made.joined.unjudged) == ((ID,), ())
    assert (one.file.branch, one.file.base, one.file.heads) == (None, None, [])
    assert (one.records, one.earlier) == ((), ())
    assert one.file.formerly is not None and one.file.formerly.acceptance_merged is not None
    names = git(tmp_path / "work", "ls-tree", "-r", "--name-only", made.sha, f"{HERE}/")
    assert f"{HERE}/after-merge/merged.yaml" not in names.splitlines()


TICKED = PHASE.replace(
    'state: " "\n      ticked_at: null', "state: x\n      ticked_at: '2026-12-08'", 1
)
ROWS, ONE = f"{AT}/{ACC}/features/{N}.yaml", f"{AT}/{FR}/plans/{PLAN}/01.yaml"
LEDGER = f"ledger/moved__{N}/{ACC}/features/{N}.yaml"


@pytest.mark.parametrize(
    "change",
    [
        lambda f: {ONE: TICKED},
        lambda f: {ONE: re.sub(r"(completion:\n\s+at:) null", r"\1 '2026-12-08'", PHASE)},
        lambda f: {f"{AT}/merged.yaml": f[f"{AT}/merged.yaml"] + "  archived: [x]\n"},
        lambda f: {f"{AT}/merged.yaml": f[f"{AT}/merged.yaml"] + "  closeout: true\n"},
        lambda f: {f"{AT}/merged.yaml": f[f"{AT}/merged.yaml"].replace("  moved: true\n", "")},
        lambda f: {ROWS: f[ROWS].replace("not-implemented", "unwired", 1)},
        lambda f: {LEDGER: old.rows(feature=N, changes=amendment(
            "w1", "set-status", status="unwired", notes="n"))},
        lambda f: {f"features/feat__other/{ACC}/features/2026-12-01-o.yaml": old.rows(
            feature="2026-12-01-o", changes=amendment("w2", "add-level", level="unit=x:y"))},
        lambda f: {f"{AT}/{FR}/runs/r.yaml": old.cursor(
            f"moved/{N}", spec=f"{FR}/specs/{N}-design.md")},
    ],
    ids=["a step ticked", "a phase completed", "archived", "closed out", "merged by a person",
         "a row past it", "a row amended past it", "a row another feature amended", "a run"],
)  # fmt: skip
def test_work_on_it_began_so_it_stays_merged(
    tmp_path: Path, change: Callable[[dict[str, str]], Mapping[str, str | None]]
) -> None:
    assert change(waits("x", "w")).items() - waits("x", "w").items(), "the case changes nothing"
    made, one = converted(tmp_path, change)
    assert made.joined.never_started == () and made.joined.unjudged == ()
    assert one.file.base is not None and one.records


@pytest.mark.parametrize(
    ("change", "later", "why"),
    [
        (lambda f: {ONE: "a: [\n"}, {}, "01.yaml cannot be read"),
        (lambda f: {}, {ONE: PHASE + "# later\n"}, "changed after the move"),
        (lambda f: {ONE: "phase: {}\n"}, {}, "no plan whose steps could say, and 2 acceptance"),
    ],
    ids=["a phase nobody can read", "a plan edited since", "a plan with no steps"],
)
def test_one_that_cannot_be_told_keeps_its_record_and_is_named(
    tmp_path: Path, change: Callable[[dict[str, str]], Mapping[str, str | None]],
    later: Mapping[str, str | None], why: str,
) -> None:  # fmt: skip
    made, one = converted(tmp_path, change, later)
    assert made.joined.never_started == ()
    ((named, said),) = made.joined.unjudged
    assert named == ID and why in said
    assert one.file.base is not None and one.records


def test_a_branch_starts_it_after_the_conversion_and_its_rows_stay_merged(
    quiet: Shop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    merged = git(quiet.product, "rev-parse", "origin/main")
    monkeypatch.setenv("GIT_COMMITTER_DATE", git(quiet.product, "show", "-s", "--format=%cI",
                                                 merged))  # fmt: skip
    quiet.write(tmp_path, waits(merged, merged))
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    git(quiet.product, "fetch", "-q", "origin")
    assert str(tmp_path) in git(quiet.product, "remote", "get-url", "--push", "origin")
    tip = git(quiet.product, "rev-parse", "origin/fr")
    made = build(quiet.product, tip, product=quiet.product, default_branch="main")
    git(quiet.product, "push", "-q", "origin", f"{made.sha}:refs/heads/fr")
    git(quiet.product, "fetch", "-q", "origin")

    # Conversion can put its merge ahead of the wall clock. Date both descendants after it.
    converted_at = int(git(quiet.product, "show", "-s", "--format=%ct", made.sha))
    at = quiet.on("feat/waits-for-it")
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"@{converted_at + 1} +0000")
    quiet.fr(at, "run", "adopt", ID)
    claimed = parse_feature(quiet.show(f"{HERE}/feature.yaml"))
    assert claimed.branch == "feat/waits-for-it"
    assert {r.id for r in effective(at).matrix.rows} == {"w1", "w2"}

    before = quiet.show(f"{HERE}/acceptance.yaml")
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"@{converted_at + 2} +0000")
    quiet.fr(at, "acceptance", "set-status", "--id", "w1", "--status", "unwired", "--notes", "n")
    top = Path(next(w.split()[1] for w in git(
        at, "worktree", "list", "--porcelain").splitlines()
        if w.startswith("worktree ") and w.endswith("/fr")))  # fmt: skip
    now = yaml.safe_load((top / HERE / "acceptance.yaml").read_text())
    assert now["rows"] == yaml.safe_load(before)["rows"]
    assert [(a["row"], a["status"]) for a in now["amendments"]] == [("w1", "unwired")]
    assert {r.id: r.status for r in effective(at).matrix.rows}["w1"] == "unwired"
