"""A conversion is compared with the branch it was made of before anything is pushed (spec
2026-12-12-fr-branch-layout R15, R17): broken one way at a time, each refusal names what is
different."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest
from fr.acceptance.fold import clear_fold_cache
from fr.artifacts.clean_layout import CleanLayout
from fr.placement import convert
from fr.placement.convert import Built, build
from fr.placement.convert_check import Checked, _Check, check
from fr.placement.join import OldTree, Version
from fr.placement.merged import merged_features
from fr.placement.unconverted import commit_of

from tests.unit import old_answers as world
from tests.unit import old_branch as old
from tests.unit.old_branch import ACC, DAY, FR, T0, git
from tests.unit.placement_product import _home
from tests.unit.test_never_started import TICKED, waits
from tests.unit.test_old_layout import old as old_layout

__all__ = ["_home"]

A, B, C, W = ("features/2026-12/a", "features/2026-10/b", "features/2026-10/c",
              "features/2026-12/w")  # fmt: skip
OLD_A = "features/feat__a"
STAGES = {"_files", "_claims", "_merged", "_frozen", "_rows", "_debts", "_gates", "_valid"}


@pytest.fixture(autouse=True)
def _fresh() -> None:
    clear_fold_cache()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    repo = tmp_path / "work"
    world.world(repo)
    return repo


def merges(repo: Path) -> dict[str, str]:
    """The merge of each feature; git alone knows feat/a's, and no record names it."""
    return {f.feature: f.sha for f in merged_features(old_layout(repo), repo).features}


def made(repo: Path) -> Built:
    return build(repo, tip(repo), product=repo, default_branch="main", merges=merges(repo))


def tip(repo: Path) -> str:
    return commit_of(repo, "refs/remotes/origin/fr")


def asked(repo: Path, built: Built, only: str | None = None,
          patch: pytest.MonkeyPatch | None = None) -> Checked:  # fmt: skip
    """What the check says, or what its one stage *only* says (after the files, whose places
    the others ask for, and which would name most of what is broken here first)."""
    if patch is not None:
        files = _Check._files

        def quietly(self: _Check) -> None:
            files(self)
            self.problems.clear()

        patch.setattr(_Check, "_files", quietly)
        for name in STAGES - {"_files", only}:
            patch.setattr(_Check, name, lambda self: None)
    return check(repo, tip(repo), built, product=repo, placement="quiet", now=world.NOW)


def changed(repo: Path, built: Built, files: Mapping[str, str | None],
            parents: tuple[str, ...] = ()) -> Built:  # fmt: skip
    """*built* with *files* as given at its merge commit (None: gone); its history as it was."""
    git(repo, "read-tree", "--reset", built.sha)
    for path, text in files.items():
        if text is None:
            git(repo, "update-index", "--force-remove", path)
            continue
        blob = git(repo, "hash-object", "-w", "--stdin", stdin=text.encode())
        git(repo, "update-index", "--add", "--cacheinfo", f"100644,{blob},{path}")
    tree = git(repo, "write-tree")
    git(repo, "read-tree", "--reset", "HEAD")
    parents = parents or tuple(git(repo, "show", "-s", "--format=%P", built.sha).split())
    when = git(repo, "show", "-s", "--format=%ct", built.sha)  # as the conversion dates it
    sha = old.commits(repo, "refs/wrong", [(int(when), {})])
    whole = git(repo, "cat-file", "commit", sha).replace(
        git(repo, "rev-parse", f"{sha}^{{tree}}"),
        "\nparent ".join((tree, *parents)), 1,
    )  # fmt: skip
    git(repo, "update-ref", "-d", "refs/wrong")
    sha = git(repo, "hash-object", "-t", "commit", "-w", "--stdin", stdin=f"{whole}\n".encode())
    return dataclasses.replace(built, sha=sha)


def show(repo: Path, built: Built, path: str) -> str:
    return git(repo, "show", f"{built.sha}:{path}") + "\n"


def test_a_carried_run_keeps_its_original_verification_default(repo: Path, monkeypatch) -> None:
    from fr.placement.convert_check import _ComparisonLayout
    from fr.workflow.resolve import recorded_workflow

    from tests.unit.shipped_env import defaults_root

    old_tree = old_layout(repo)
    layout = _ComparisonLayout(old_tree.root, None, repo, "quiet")
    merged = layout.as_merged(merged_features(layout, repo))
    shapes = merged.shapes_elsewhere(f"moved__{world.B}")
    shipped = repo / "shipped"
    shipped.mkdir()
    (shipped / "fr-goal.yaml").write_text(
        "workflow: fr-goal\nschema: 2\nunit: run\nverification: client-live\n"
    )
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "workflows")))
    assert recorded_workflow("fr-goal", repo).verification == "client-live"
    assert shapes == ["fr-goal@1"]
    assert recorded_workflow(shapes[0], repo).verification == "candidate"


def test_a_whole_conversion_has_no_difference(repo: Path) -> None:
    said = asked(repo, made(repo))
    assert said.problems == () and said.expected == ()
    assert said.counts["rows"] == 7 and said.counts["rows that wait for a label"] == 2
    assert said.counts["debt lines"] == 9 and said.counts["runs whose gates were compared"] == 2
    assert said.counts["files"] == 25 and said.counts["merged"] == 4


def test_rows_added_after_a_merge_nobody_recorded_are_kept_beside_what_merged(repo: Path) -> None:
    """Without the merge that git knows, the later fragment has the place of the merged one, and
    `fr validate artifacts` fails as it did not."""
    built = made(repo)
    assert "late" not in show(repo, built, f"{A}/acceptance.yaml")
    assert "late" in show(repo, built, f"{A}/after-merge/late/acceptance.yaml")
    assert f"{A}/after-merge/merged.yaml" not in git(repo, "ls-tree", "-r", "--name-only",
                                                     built.sha).split()  # fmt: skip
    without = build(repo, tip(repo), product=repo, default_branch="main")
    (said,) = asked(repo, without).problems
    assert said == "2026-12-a: acceptance.yaml: not as at its merge"


def test_a_gate_pass_recorded_after_a_merge_never_froze(repo: Path) -> None:
    ref = "refs/remotes/origin/fr"
    passed = ("schema_version: 1\npasses:\n- gate: devops\n  walks: ran\n"
              "  at: '2026-12-12T18:39:34Z'\n  pr: 7\n")  # fmt: skip
    old.commits(repo, ref, [(T0 + 9 * DAY + 60, {"ledger/feat__w/gate-passes.yaml": passed})],
                parent=tip(repo))  # fmt: skip
    built = made(repo)
    assert show(repo, built, f"{W}/after-merge/gate-passes.yaml") == passed
    assert asked(repo, built).problems == ()


Break = Callable[[Path, Built], Mapping[str, str | None]]


def edit(path: str, before: str, after: str) -> Break:
    def edited(repo: Path, built: Built) -> dict[str, str | None]:
        text = show(repo, built, path)
        assert before in text, path
        return {path: text.replace(before, after)}

    return edited


def swapped(one: str, other: str, *names: str) -> Break:
    """The ids *names* of two features, each in the other's `feature.yaml`."""

    def swap(repo: Path, built: Built) -> dict[str, str | None]:
        out: dict[str, str | None] = {}
        for path in (f"{one}/feature.yaml", f"{other}/feature.yaml"):
            text = show(repo, built, path)
            for a, b in (names, names[::-1]):
                if a in text:
                    out[path] = text.replace(a, b)
                    break
        assert len(out) == 2
        return out

    return swap


SPEC = f"{OLD_A}/{FR}/specs/{world.A}-design.md"


@pytest.mark.parametrize(
    ("broken", "stage", "names"),
    [
        (lambda *_: {f"{A}/spec.md": None}, "_files", [SPEC, "lost it"]),
        (edit(f"{A}/plans/a/_prose.md", "A plan", "B plan"), "_files",
         [f"{OLD_A}/{FR}/plans/{world.A}/_prose.md", "holds what the old branch never did"]),
        (lambda *_: {f"{A}/surprise.md": "x\n"}, "_files", ["surprise.md", "explains it"]),
        (lambda *_: {f"{A}/after-merge/spec-journal.md": None}, "_files",
         [f"ledger/feat__a/{FR}/journals/specs/{world.A}.md", "lost"]),
        (edit(f"{A}/after-merge/spec-journal.md", "step 2 ran", "step 2 failed"), "_files",
         [f"ledger/feat__a/{FR}/journals/specs/{world.A}.md", "entries"]),
        (swapped(B, C, f"spec: {world.B}", f"spec: {world.C}"), "_files",
         [f"{FR}/specs/{world.B}-design.md"]),
        (edit(f"{A}/feature.yaml", f"a: {world.A}", "a: 2026-12-01-z"), "_files",
         [f"{OLD_A}/{FR}/plans/{world.A}", "no feature holds"]),
        (edit(f"{W}/feature.yaml", "  - feat__w\n", "  - feat__v\n"), "_files",
         ["features/feat__w", "what became of it"]),
        (edit(f"{A}/feature.yaml", "base: ", "base: 0000000"), "_valid", [f"{A}/feature.yaml"]),
        (edit(f"{B}/after-merge/acceptance.yaml", "status: unwired", "status: manual"), "_rows",
         ["row b2", "unwired", "manual"]),
        (lambda *_: {f"{A}/after-merge/acceptance.yaml": None}, "_debts", ["debt", "acceptance"]),
        (edit(f"{A}/after-merge/spec-journal.md", "kind=discovery", "kind=owed"), "_gates",
         ["run r-a", "Plan step 2"]),
        (lambda *_: {f"{A}/after-merge/spec-journal.md": None}, "_gates",
         ["run r-a", "Plan step 2"]),
        (edit(f"{A}/spec-journal.md", "owed_key", "owed_kex"), "_debts", [f"spec:{world.A}#step1"]),
        (edit(f"{A}/plans/a/01.yaml", "state: ' '", "state: x"), "_debts", ["debt"]),
        (edit(f"{A}/plans/a/_meta.yaml", "schema_version: 2", "schema_version: two"), "_valid",
         [f"{A}/plans/a/_meta.yaml"]),
        (lambda *_: {f"{A}/note.txt": "x\n"}, "_valid", ["note.txt"]),
        (lambda *_: {f"{A}/plans/a/02.yaml": "x: 1\n"}, "_valid",
         ["2026-12-a", "02.yaml", "not as at its merge"]),
    ],
)  # fmt: skip
def test_each_thing_that_differs_is_refused_by_name(
    repo: Path, broken: Break, stage: str, names: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    built = changed(repo, (whole := made(repo)), broken(repo, whole))
    every = asked(repo, built).problems
    assert any(all(n in p for n in names) for p in every), "\n".join(every)
    if stage != "_files":  # and the stage that looks for it sees it by itself
        alone = asked(repo, built, stage, monkeypatch).problems
        assert any(all(n in p for n in names) for p in alone), "\n".join(alone)


@pytest.mark.parametrize(
    ("broken", "names"),
    [
        (edit(f"{C}/feature.yaml", f"spec: {world.C}", f"spec: {world.C}\n  runs: {{zz: r-a}}"),
         ["2026-10-c", "runs", "r-a"]),
        (edit(f"{A}/feature.yaml", "    r-a: r-a", "    r-a: r-a\n    zz: r-a"),
         ["2026-12-a", "runs", "zz"]),
        (edit(f"{C}/feature.yaml", f"spec: {world.C}", f"spec: {world.C}\n  runs: {{zz: r-z}}"),
         ["2026-10-c", "runs", "r-z"]),
        (edit(f"{C}/feature.yaml", f"spec: {world.C}",
              f"spec: {world.C}\n  plans: {{zz: {world.A}}}"), ["2026-10-c", "plans", world.A]),
        (edit(f"{C}/feature.yaml", f"spec: {world.C}", f"spec: {world.C}\n  debug: {{zz: z}}"),
         ["2026-10-c", "debug", "zz"]),
        (edit(f"{B}/feature.yaml", f"spec: {world.B}", f"spec: {world.C}"),
         ["2026-10-b", "spec", world.C]),
        (edit(f"{C}/feature.yaml", f"spec: {world.C}",
              f"spec: {world.C}\n  paths: {{notes/x.md: spec.md}}"), ["2026-10-c", "notes/x.md"]),
        (edit(f"{C}/feature.yaml", "  - moved__", "  - feat__a\n  - moved__"),
         ["2026-10-c", OLD_A]),
        (edit(f"{C}/feature.yaml", f"  - moved__{world.C}\n",
              f"  - moved__{world.C}\n  - feat__gone\n"), ["2026-10-c", "features/feat__gone"]),
        (lambda *_: {"repo/formerly.yaml": "features: [feat__a]\n"}, ["repo", OLD_A]),
        (lambda *_: {"repo/formerly.yaml": "paths: {notes/x.md: x.md}\n"}, ["repo", "notes/x.md"]),
    ],
)  # fmt: skip
def test_an_old_name_a_feature_never_had_is_refused(
    repo: Path, broken: Break, names: list[str]
) -> None:
    """Every reader would find the feature, or call the name ambiguous, by a false one."""
    built = changed(repo, (whole := made(repo)), broken(repo, whole))
    every = asked(repo, built).problems
    assert any(all(n in p for n in names) and "never" in p for p in every), "\n".join(every)


def test_a_directory_that_held_only_what_is_no_features_is_none_of_one(repo: Path) -> None:
    """`fr placement move` made one for the rows no spec owns."""
    ref, top = "refs/remotes/origin/fr", "features/moved__legacy"
    merged = {f"{top}/{n}": git(repo, "show", f"{ref}:features/moved__{world.C}/{n}") + "\n"
              for n in ("BASE", "HEADS", "merged.yaml")}  # fmt: skip
    old.commits(repo, ref, [(T0 + 10 * DAY, {
        **merged, f"{top}/OWNER": "moved/legacy\n",
        f"{top}/{ACC}/features/legacy.yaml": world.rows("l1", feature="legacy"),
    })], parent=tip(repo))  # fmt: skip
    built = made(repo)
    assert "moved__legacy" in show(repo, built, "repo/formerly.yaml")
    assert asked(repo, built).problems == ()


def test_a_name_that_one_old_directory_had_is_not_ambiguous_afterwards(repo: Path) -> None:
    built = changed(repo, (whole := made(repo)), edit(
        f"{C}/feature.yaml", f"spec: {world.C}", f"spec: {world.C}\n  runs: {{zz: r-a}}"
    )(repo, whole))  # fmt: skip
    said = [p for p in asked(repo, built).problems if f"{OLD_A}/{FR}/runs/r-a.yaml" in p]
    assert len(said) == 1 and "names several features" in said[0], said


def unread(repo: Path, monkeypatch: pytest.MonkeyPatch,
           why: Callable[[str, Path], str]) -> Checked:  # fmt: skip
    """The check when the gates of run r-a cannot be told, for the reason *why* gives from the
    side and the root it is read from."""
    from fr.verification import exit as exits

    asks = exits.run_exit

    def run_exit(product: Path, state: Any, *, rows: Any, layout: Any) -> Any:
        if state.run != "r-a":
            return asks(product, state, rows=rows, layout=layout)
        if isinstance(layout, CleanLayout):
            raise ValueError(why("new", layout.top))
        raise ValueError(why("old", layout.root))

    monkeypatch.setattr(exits, "run_exit", run_exit)
    return asked(repo, made(repo))


def test_two_gate_readings_that_fail_for_other_reasons_are_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = unread(repo, monkeypatch, lambda side, _: f"the {side} one cannot be read")
    (line,) = [p for p in said.problems if p.startswith("gates of run")]
    assert "r-a (feat/a)" in line and "the old one" in line and "the new one" in line


def test_the_same_failure_on_both_sides_is_told_and_is_no_comparison(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where it is and which commit it is at differ between the sides, and say nothing."""
    where = {"old": f"{OLD_A}/{FR}/runs/r-a.yaml", "new": f"{A}/runs/r-a/run.yaml"}
    at = {"old": tip(repo), "new": made(repo).sha}
    said = unread(
        repo,
        monkeypatch,
        lambda side, top: f"{top}/{where[side]} at {at[side][:12]}: no \x1b[2K step",
    )
    assert said.problems == () and said.expected == ()
    (line,) = said.unread
    assert "r-a (feat/a)" in line and "ValueError" in line and "no \\x1b[2K step" in line
    assert said.counts["runs whose gates were compared"] == 1


def test_a_cursor_nobody_can_read_is_named_and_is_no_comparison(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ref, at = "refs/remotes/origin/fr", f"features/feat__open/{FR}/runs"
    old.commits(repo, ref, [(T0 + 10 * DAY, {f"{at}/r-bad.yaml": "run: r-bad\nsteps: 3\n"})],
                parent=tip(repo))  # fmt: skip
    said = asked(repo, made(repo))
    assert said.problems == (), "\n".join(said.problems)
    (line,) = said.unread
    assert "r-bad" in line and "steps" in line
    assert said.counts["runs whose gates were compared"] == 2


def _newer_cursor(repo: Path) -> str:
    """A cursor of an open feature that a newer fr wrote (the v13 one on origin/fr, gh#2033)."""
    from fr.artifacts.registry import artifact_kind

    at = f"features/feat__open/{FR}/runs/r-new.yaml"
    stamp = artifact_kind("run").current_version + 1
    text = f"schema_version: {stamp}\nrun: r-new\nbranch: feat/open\n"
    old.commits(repo, "refs/remotes/origin/fr", [(T0 + 10 * DAY, {at: text})], parent=tip(repo))
    return at


def test_a_cursor_a_newer_fr_wrote_is_named_and_the_rest_is_compared(repo: Path) -> None:
    """Read per file, as every reader of the branch reads: the file is named as not read on
    both sides, and everything else is compared as before."""
    _newer_cursor(repo)
    said = asked(repo, made(repo))
    assert said.problems == (), "\n".join(said.problems)
    (line,) = said.unread
    assert "r-new" in line and "newer fr" in line, line
    assert said.counts["runs whose gates were compared"] == 2


def test_a_cursor_only_one_side_cannot_read_is_a_difference(repo: Path) -> None:
    _newer_cursor(repo)
    built = made(repo)
    place = next(p for p in git(repo, "ls-tree", "-r", "--name-only", built.sha).split()
                 if "/runs/" in p and "r-new" in p)  # fmt: skip
    readable = "schema_version: 1\nrun: r-new\nbranch: feat/open\n"
    said = asked(repo, changed(repo, built, {place: readable}))
    assert [p for p in said.problems if "only the old branch cannot read it" in p], said.problems


def otherwise(repo: Path, tmp_path: Path, without: Mapping[str, str | None]) -> Built:
    """What an engine would make of the branch that read the files *without* otherwise, all
    through its history; its merge commit says it is of the real one."""
    apart = tmp_path / "apart"
    world.world(apart, without)
    git(repo, "fetch", "-q", str(apart), "+refs/remotes/origin/fr:refs/apart")
    wrong = build(repo, commit_of(repo, "refs/apart"), product=repo, default_branch="main",
                  merges=merges(repo))  # fmt: skip
    git(repo, "update-ref", "-d", "refs/apart")
    return changed(repo, wrong, {}, parents=(tip(repo), wrong.chain))


def test_a_walk_that_waits_for_its_gate_and_would_count_now_is_refused(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = git(repo, "show", f"origin/fr:{SPEC}") + "\n"
    ungated = text.replace("- rt: live — walk it\ngate: rt=tester\n", "")
    assert ungated != text
    built = otherwise(repo, tmp_path, {SPEC: ungated})
    assert any(f"{A}/spec.md" in p for p in asked(repo, built).problems)
    said = asked(repo, built, "_rows", monkeypatch).problems
    assert any("what would change row rt" in p for p in said), said
    assert any(p.startswith("row rt: ") and "walked" in p for p in said), said


def test_what_a_feature_froze_is_compared_where_it_froze(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The files at the tip are right, and the conversion's history is not."""
    prose = f"{OLD_A}/{FR}/plans/{world.A}/_prose.md"
    wrong = otherwise(repo, tmp_path, {prose: "# Another\n"})
    built = changed(repo, wrong, {f"{A}/plans/a/_prose.md": "# A plan\n"})
    said = asked(repo, built, "_frozen", monkeypatch).problems
    assert said == (f"{prose}: {A}/plans/a/_prose.md is frozen at another version",)


def test_two_amendments_in_another_order_are_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both amend row ra on one base, so the later one's status stands."""
    read, late = convert._Source.read, f"ledger/feat__a/{ACC}/features/{world.A}.yaml"

    def later(source: convert._Source) -> OldTree:
        tree = read(source)
        files = [
            dataclasses.replace(f, versions=tuple(Version(v.when + DAY, v.blob)
                                                  for v in f.versions))
            if f.path == late else f for f in tree.files
        ]  # fmt: skip
        return dataclasses.replace(tree, files=tuple(files))

    monkeypatch.setattr(convert._Source, "read", later)
    built = made(repo)
    said = [p for p in asked(repo, built).problems if p.startswith("row ra")]
    assert said and "unwired" in said[0] and "failing" in said[0], said


def waiting(tmp_path: Path, **kwargs: str) -> tuple[Path, str]:
    repo = tmp_path / "waiting"
    facts = old.product(repo, {"feat/other": T0})["feat/other"]
    git(repo, "remote", "add", "origin", str(tmp_path / "nowhere.git"))
    files: dict[str, str | None] = dict(waits(facts[2], facts[0]))
    for path, text in kwargs.items():
        (found,) = [p for p in files if p.endswith(path.replace("_", ".", 1))]
        files[found] = text
    return repo, old.commits(repo, "refs/heads/fr", [(T0, files)])


def test_a_spec_nobody_started_is_the_one_difference_expected(tmp_path: Path) -> None:
    repo, at = waiting(tmp_path)
    built = build(repo, at, product=repo, default_branch="main")
    said = check(repo, at, built, product=repo, placement="quiet", now=world.NOW)
    assert said.problems == ()
    assert [e.partition(":")[0] for e in said.expected] == ["2026-12-waits"]
    assert "nobody ever worked on it" in said.expected[0]


def _with_newer_cursor(repo: Path, at: str, names_the_spec: bool) -> str:
    """*at* and one commit more: a cursor of another feature that a newer fr wrote."""
    from fr.artifacts.registry import artifact_kind

    spec = next(p for p in git(repo, "ls-tree", "-r", "--name-only", at).split()
                if p.endswith("-design.md"))  # fmt: skip
    stamp = artifact_kind("run").current_version + 1
    said = f"steps:\n  brainstorm:\n    emitted:\n      spec: {spec.split('/', 2)[2]}\n"
    text = f"schema_version: {stamp}\nrun: r-new\nbranch: feat/other\n" + (
        said if names_the_spec else ""
    )
    rel = f"features/feat__other/{FR}/runs/r-new.yaml"
    # its usage file has the same name (as on origin/fr): the cursor is found by its folder
    usage = f"features/feat__other/{FR}/usage/r-new.yaml"
    files = {rel: text, usage: "usd: 1\n"}
    return old.commits(repo, "refs/heads/fr", [(T0 + DAY, files)], parent=at)


@pytest.mark.parametrize("names", [False, True], ids=["names nothing", "names the spec"])
def test_a_cursor_no_reader_can_read_is_searched_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, names: bool
) -> None:
    """Whether anyone started a spec is read from every run: one a newer fr wrote is searched
    by its bytes, never skipped and never a failure of the whole question (it was: "what
    merged cannot be compared")."""
    repo, at = waiting(tmp_path)
    at = _with_newer_cursor(repo, at, names)
    monkeypatch.setattr("fr.placement.join._Started._began", lambda *_: False)
    built = build(repo, at, product=repo, default_branch="main")
    said = check(repo, at, built, product=repo, placement="quiet", now=world.NOW)
    assert not [p for p in said.problems if "cannot be compared" in p], said.problems
    assert said.problems == (), said.problems
    assert [ln.partition(":")[0] for ln in said.unread if not ln.startswith("debt: ")] == [
        "the cursor features/2026-12/other/runs/r-new/run.yaml"
    ]
    # a run that names the spec takes it into its feature (the engine reads the bytes too),
    # and its plan into that feature's branch, where the move had named none: whether that is
    # right cannot be told, and that is said
    assert any("nobody ever worked on it" in e for e in said.expected) is not names
    assert not [e for e in said.expected if "never existed" in e]
    assert bool(_of_the_branch(said.unread, "feat/other")) is names, said.unread


def test_the_engines_word_that_nobody_started_is_not_enough(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One step of its plan is done: the check reads that from the old branch itself."""
    repo, at = waiting(tmp_path, **{"01_yaml": TICKED})
    assert build(repo, at, product=repo, default_branch="main").joined.never_started == ()
    monkeypatch.setattr("fr.placement.join._Started._began", lambda *_: False)
    built = build(repo, at, product=repo, default_branch="main")
    assert built.joined.never_started == ("2026-12-waits",)
    said = check(repo, at, built, product=repo, placement="quiet", now=world.NOW)
    assert any(p.startswith("2026-12-waits: it merged at no commit") for p in said.problems)


def test_a_question_that_cannot_be_asked_is_a_difference(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object, **__: object) -> None:
        raise OSError("the disk is gone")

    built = made(repo)
    monkeypatch.setattr("fr.debt.engine.compute", broken)
    assert asked(repo, built).problems == (
        "the debt cannot be compared: OSError: the disk is gone",
    )


def _dated(monkeypatch: pytest.MonkeyPatch, old_days: int | None, new_days: int | None) -> None:
    """Activity of the open plan on either side, in days before `world.NOW` (None: undated)."""
    from datetime import timedelta

    from fr.debt import engine

    def times(placement: str, plan_dir: Path) -> list[Any]:
        if plan_dir.name not in ("2026-12-11-open", "open"):
            return []
        days = new_days if "features/20" in plan_dir.as_posix() else old_days
        return [] if days is None else [world.NOW - timedelta(days=days)]

    monkeypatch.setattr(engine, "_fr_plan_times", times)
    monkeypatch.setattr(engine, "_last_commit", lambda *_, **__: None)


def test_losing_recent_activity_must_not_make_an_open_plan_stale(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A date on both sides does not suffice: compare current debt, not eventual debt."""
    built = made(repo)
    _dated(monkeypatch, old_days=13, new_days=15)
    assert asked(repo, built).problems == ("debt: the plan 2026-12-11-open is under stale",)


def test_a_plan_only_one_side_can_date_is_a_difference(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = made(repo)
    _dated(monkeypatch, old_days=15, new_days=None)
    assert asked(repo, built).problems == (
        "debt: the plan 2026-12-11-open has no activity git can date after the conversion, "
        "and had before it",
    )


def test_a_plan_only_the_conversion_can_date_is_a_difference(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = made(repo)
    _dated(monkeypatch, old_days=None, new_days=15)
    assert asked(repo, built).problems == (
        "debt: the plan 2026-12-11-open has activity git can date after the conversion, "
        "and had none before it",
    )


# --- the open plans' branches and last activity (#2090) -----------------------------

OPEN = "2026-12-11-open"
OPEN_FEATURE = "features/2026-12/open/feature.yaml"
FILES_AT = T0 + 10 * DAY
"""When the world wrote every file of the open plan."""


def _activity(monkeypatch: pytest.MonkeyPatch, old_at: int, new_at: int) -> None:
    """The open plan's directory last changed at *old_at* before the conversion and at *new_at*
    after it (epoch seconds); git answers the rest."""
    from datetime import UTC, datetime

    from fr.debt import engine

    def times(placement: str, plan_dir: Path) -> list[Any]:
        if plan_dir.name not in (OPEN, "open"):
            return []
        at = new_at if "features/20" in plan_dir.as_posix() else old_at
        return [datetime.fromtimestamp(at, tz=UTC)]

    monkeypatch.setattr(engine, "_fr_plan_times", times)


def _branch_line(after: str, before: str) -> str:
    return (f"debt: the plan {OPEN} is of the branch {after} after the conversion, and was of "
            f"{before} before it")  # fmt: skip


@pytest.mark.parametrize("stale", [True, False], ids=["both-stale", "neither-stale"])
@pytest.mark.parametrize(
    ("branch", "after"),
    [("branch: feat/other\n", "feat/other"), ("", "(none)")],
    ids=["changed", "lost"],
)
def test_a_conversion_that_moves_an_open_plans_branch_is_a_difference(
    repo: Path, monkeypatch: pytest.MonkeyPatch, stale: bool, branch: str, after: str
) -> None:
    at = FILES_AT if stale else world.NOW.timestamp() - DAY
    _activity(monkeypatch, int(at), int(at))
    built = made(repo)
    feature = show(repo, built, OPEN_FEATURE).replace("branch: feat/open\n", branch)
    built = changed(repo, built, {OPEN_FEATURE: feature})
    said = asked(repo, built, "_debts", monkeypatch)
    assert said.problems.count(_branch_line(after, "feat/open")) == 1, said.problems


def test_a_conversion_that_gives_an_open_plan_a_branch_is_a_difference(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.clean_layout import CleanLayout
    from fr.placement import convert_check

    real = convert_check._Side.open_branches

    def unowned_before(self: Any) -> dict[str, str]:
        return real(self) if isinstance(self.layout, CleanLayout) else {}

    monkeypatch.setattr(convert_check._Side, "open_branches", unowned_before)
    said = asked(repo, made(repo), "_debts", monkeypatch)
    assert said.problems == (_branch_line("feat/open", "(none)"),)


def _active(at: int) -> str:
    from datetime import UTC, datetime

    return datetime.fromtimestamp(at, tz=UTC).isoformat()


def test_a_last_commit_that_only_took_a_file_away_is_expected(repo: Path) -> None:
    """The conversion dates the plan by the files it still has; the old directory by the
    commit that took one away."""
    removed_at = FILES_AT + 3600
    prose = f"features/feat__open/{FR}/plans/{OPEN}/_prose.md"
    sha = old.commits(repo, "refs/heads/removal", [(removed_at, {prose: None})], parent=tip(repo))
    git(repo, "update-ref", "refs/remotes/origin/fr", sha)
    git(repo, "update-ref", "-d", "refs/heads/removal")

    said = asked(repo, made(repo))

    assert said.problems == ()
    (line,) = [e for e in said.expected if OPEN in e]
    assert _active(FILES_AT) in line and _active(removed_at) in line
    assert "dates each file the plan still has by its own last commit" in line


def _journaled(repo: Path, at: int) -> None:
    """The open plan's journal, written at *at*: outside the plan's directory in the old
    layout, inside it after the conversion."""
    path = f"features/feat__open/{FR}/journals/plans/{OPEN}.md"
    sha = old.commits(
        repo, "refs/heads/journal", [(at, {path: old.journal(OPEN, "one")})], parent=tip(repo)
    )
    git(repo, "update-ref", "refs/remotes/origin/fr", sha)
    git(repo, "update-ref", "-d", "refs/heads/journal")


def test_a_journal_that_joins_the_plans_directory_dates_it_later(repo: Path) -> None:
    """The conversion puts the plan's journal in the plan's directory, so an entry written
    after the plan's own last commit is the directory's last change."""
    journaled_at = FILES_AT + 3600
    _journaled(repo, journaled_at)

    said = asked(repo, made(repo))

    assert said.problems == ()
    (line,) = [e for e in said.expected if OPEN in e]
    assert _active(FILES_AT) in line and _active(journaled_at) in line


@pytest.mark.parametrize("off", [900, -900], ids=["later", "earlier"])
def test_a_journal_explains_no_other_date_than_its_own(
    repo: Path, monkeypatch: pytest.MonkeyPatch, off: int
) -> None:
    _journaled(repo, FILES_AT + 3600)
    _activity(monkeypatch, FILES_AT, FILES_AT + 3600 + off)
    said = asked(repo, made(repo), "_debts", monkeypatch)
    assert len(said.problems) == 1 and OPEN in said.problems[0], said.problems


@pytest.mark.parametrize("new_at", [FILES_AT + 1800, FILES_AT - 1800], ids=["later", "earlier"])
def test_a_conversion_that_dates_the_plan_otherwise_than_its_files_is_a_difference(
    repo: Path, monkeypatch: pytest.MonkeyPatch, new_at: int
) -> None:
    _activity(monkeypatch, FILES_AT + 3600, new_at)
    said = asked(repo, made(repo), "_debts", monkeypatch)
    assert said.problems == (
        f"debt: the plan {OPEN} was last active at {_active(new_at)} after the conversion, and "
        f"at {_active(FILES_AT + 3600)} before it",
    )
    assert not [e for e in said.expected if OPEN in e]


def test_the_files_date_explains_a_difference_of_last_activity_alone(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _activity(monkeypatch, FILES_AT + 3600, FILES_AT)
    said = asked(repo, made(repo), "_debts", monkeypatch)
    assert said.problems == ()
    assert [e for e in said.expected if OPEN in e]


def test_a_changed_debt_list_is_reported_beside_another_last_activity(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Under stale before and not after: never explained away by the files' date."""
    _activity(monkeypatch, FILES_AT + 3600, int(world.NOW.timestamp()) - DAY)
    said = asked(repo, made(repo), "_debts", monkeypatch)
    assert said.problems == (f"debt: the plan {OPEN} is no more under stale",)


def _on_the_product_branch(repo: Path, at: int) -> None:
    """A commit of feat/open on the product at *at*, which both sides count as activity."""
    head = git(repo, "rev-parse", "HEAD")
    old.commits(repo, "refs/remotes/origin/feat/open", [(at, {"code.py": "x\n"})], parent=head)


def test_a_file_taken_away_after_a_commit_of_the_product_branch_is_expected(repo: Path) -> None:
    """The plan was then last active, after the conversion, at that commit, which is not the
    date of any of its files."""
    removed_at, coded_at = FILES_AT + 3600, FILES_AT + 1800
    prose = f"features/feat__open/{FR}/plans/{OPEN}/_prose.md"
    sha = old.commits(repo, "refs/heads/removal", [(removed_at, {prose: None})], parent=tip(repo))
    git(repo, "update-ref", "refs/remotes/origin/fr", sha)
    git(repo, "update-ref", "-d", "refs/heads/removal")
    _on_the_product_branch(repo, coded_at)

    said = asked(repo, made(repo))

    assert said.problems == ()
    (line,) = [e for e in said.expected if OPEN in e]
    assert all(_active(at) in line for at in (FILES_AT, coded_at, removed_at)), line


@pytest.mark.parametrize("new_at", [FILES_AT + 900, FILES_AT - 900], ids=["later", "earlier"])
def test_a_commit_of_the_product_branch_hides_no_directory_dated_otherwise(
    repo: Path, monkeypatch: pytest.MonkeyPatch, new_at: int
) -> None:
    _on_the_product_branch(repo, FILES_AT + 1800)
    _activity(monkeypatch, FILES_AT + 3600, new_at)
    said = asked(repo, made(repo), "_debts", monkeypatch)
    assert said.problems == (
        f"debt: the plan {OPEN} was last active at {_active(FILES_AT + 1800)} after the "
        f"conversion, and at {_active(FILES_AT + 3600)} before it",
    )


def _on_branch(repo: Path, built: Built, feature: str, branch: str) -> Built:
    """*built* with the branch *branch* in the `feature.yaml` of *feature*."""
    at = f"features/2026-12/{feature}/feature.yaml"
    kept = [ln for ln in show(repo, built, at).splitlines() if not ln.startswith("branch: ")]
    return changed(repo, built, {at: "\n".join([*kept, f"branch: {branch}", ""])})


def _of_the_branch(lines: tuple[str, ...], branch: str) -> list[str]:
    return [ln for ln in lines if ln.startswith("debt: the plan") and f"branch {branch} " in ln]


def test_a_branch_no_run_explains_is_refused_for_a_plan_the_move_named_none(
    tmp_path: Path,
) -> None:
    repo, at = waiting(tmp_path)
    built = build(repo, at, product=repo, default_branch="main")
    built = _on_branch(repo, built, "waits", "feat/bogus")
    said = check(repo, at, built, product=repo, placement="quiet", now=world.NOW)
    assert _of_the_branch(said.problems, "feat/bogus"), said.problems
    assert not _of_the_branch(said.expected, "feat/bogus")


def test_a_cursor_no_reader_can_read_explains_no_branch_it_does_not_hold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, at = waiting(tmp_path)
    at = _with_newer_cursor(repo, at, True)
    monkeypatch.setattr("fr.placement.join._Started._began", lambda *_: False)
    built = build(repo, at, product=repo, default_branch="main")
    built = _on_branch(repo, built, "other", "feat/bogus")
    said = check(repo, at, built, product=repo, placement="quiet", now=world.NOW)
    assert _of_the_branch(said.problems, "feat/bogus"), said.problems
    assert not _of_the_branch((*said.expected, *said.unread), "feat/bogus")


def test_the_branch_of_the_run_that_names_the_plans_spec_is_the_one_expected(
    tmp_path: Path,
) -> None:
    from tests.unit.test_never_started import N

    repo, at = waiting(tmp_path)
    run = f"features/feat__other/{FR}/runs/r.yaml"
    text = old.cursor("feat/other", spec=f"{FR}/specs/{N}-design.md")
    at = old.commits(repo, "refs/heads/fr", [(T0 + DAY, {run: text})], parent=at)
    built = build(repo, at, product=repo, default_branch="main")
    said = check(repo, at, built, product=repo, placement="quiet", now=world.NOW)
    assert _of_the_branch(said.expected, "feat/other"), said
    assert not _of_the_branch(said.problems, "feat/other")

    built = _on_branch(repo, built, "other", "feat/bogus")
    said = check(repo, at, built, product=repo, placement="quiet", now=world.NOW)
    assert _of_the_branch(said.problems, "feat/bogus"), said.problems
    assert not _of_the_branch(said.expected, "feat/bogus")


@pytest.mark.parametrize(
    ("meta", "why"),
    [("- a\n", "is no mapping"), ("a: [\n", "cannot be read")],
    ids=["a list", "no yaml"],
)
def test_a_plan_whose_meta_cannot_be_read_is_told_alone_and_the_rest_is_compared(
    tmp_path: Path, meta: str, why: str
) -> None:
    from tests.unit.test_never_started import PLAN, N

    repo, at = waiting(tmp_path)
    run = f"features/feat__other/{FR}/runs/r.yaml"
    text = old.cursor("feat/other", spec=f"{FR}/specs/{N}-design.md")
    files = {run: text, f"features/moved__{N}/{FR}/plans/{PLAN}/_meta.yaml": meta}
    at = old.commits(repo, "refs/heads/fr", [(T0 + DAY, files)], parent=at)
    built = build(repo, at, product=repo, default_branch="main")
    said = check(repo, at, built, product=repo, placement="quiet", now=world.NOW)
    assert not [p for p in said.problems if "cannot be compared" in p], said.problems
    (line,) = _of_the_branch(said.unread, "feat/other")
    assert "cannot be told" in line and "_meta.yaml" in line and why in line
    assert not _of_the_branch((*said.problems, *said.expected), "feat/other")


@pytest.mark.parametrize("part", ["feat/oth", "at/other", "other"])
def test_a_branch_that_is_part_of_the_name_an_unreadable_cursor_holds_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, part: str
) -> None:
    repo, at = waiting(tmp_path)
    at = _with_newer_cursor(repo, at, True)
    monkeypatch.setattr("fr.placement.join._Started._began", lambda *_: False)
    built = build(repo, at, product=repo, default_branch="main")
    built = _on_branch(repo, built, "other", part)
    said = check(repo, at, built, product=repo, placement="quiet", now=world.NOW)
    assert _of_the_branch(said.problems, part), said
    assert not _of_the_branch((*said.expected, *said.unread), part)
