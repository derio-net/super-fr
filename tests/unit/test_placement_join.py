"""Which files of the old quiet layout make one feature (spec 2026-12-12-fr-branch-layout
R14, R15, section D). `join` is pure, so every tree here is written by hand: one test for each
rule, then one for each case that is easy to get wrong."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import replace

import pytest
import yaml
from fr.artifacts.feature_kind import (
    parse_repo_formerly,
    problems_of,
    render_feature,
    render_repo_formerly,
)
from fr.artifacts.paths import ARTIFACT_ROOT as FR
from fr.artifacts.paths import OLD_ARTIFACT_ROOT as OLD
from fr.placement.join import (
    Joined,
    JoinedFeature,
    JoinError,
    OldDirectory,
    OldFile,
    OldTree,
    Version,
    covered,
    join,
    lost,
)

SHA = {c: c * 40 for c in "abcdef0123456789"}
DAY = 86_400
T0 = 1_796_000_000
"""2026-11-30."""


def blob(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()


class Tree:
    """An old tree, a directory at a time."""

    def __init__(self, default_branch: str | None = "main") -> None:
        self.dirs: dict[str, OldDirectory] = {}
        self.files: list[OldFile] = []
        self.default = default_branch

    def directory(
        self,
        fid: str,
        branch: str | None,
        files: dict[str, str | list[tuple[int, str]]],
        *,
        merged: str | None = None,
        at: int = T0,
        base: str | None = SHA["b"],
        heads: tuple[str, ...] = (SHA["c"],),
        gone: dict[str, str] | None = None,
        top: str = "features",
    ) -> Tree:
        """*files* with the text each has held since *at*, or (date, text) for each version. With
        *merged*, the directory froze at *at*: what was written by then is its frozen tree."""
        frozen: dict[str, str] = {k: blob(v) for k, v in (gone or {}).items()}
        for rel, given in files.items():
            rows = given if isinstance(given, list) else [(at, given)]
            versions = tuple(Version(when, blob(text)) for when, text in rows)
            self.files.append(OldFile(f"{top}/{fid}/{rel}", versions, rows[-1][1]))
            old = [v.blob for v in versions if v.when <= at]
            if old and merged is not None:
                frozen[rel] = old[-1]
        if top == "features":
            record = ((at + 1, f"- merged: {merged}\n"),) if merged else ()
            self.dirs[fid] = OldDirectory(
                fid, branch, base, heads, record, merged, at if merged else None, frozen, at
            )
        return self

    def file(self, path: str, text: str, at: int = T0) -> Tree:
        self.files.append(OldFile(path, (Version(at, blob(text)),), text))
        return self

    def join(self) -> Joined:
        return join(OldTree(tuple(self.dirs.values()), tuple(self.files), self.default))


def cursor(branch: str, started: str = "2026-12-01T00:00:00Z", **emitted: str) -> str:
    gave = "".join(f"      {k}: {v}\n" for k, v in emitted.items())
    return f"run: x\nbranch: {branch}\nstarted: '{started}'\nsteps:\n  s:\n    state: done\n" + (
        f"    emitted:\n{gave}" if gave else ""
    )


def spec(slug: str) -> str:
    return f"{FR}/specs/{slug}-design.md"


def plan(slug: str) -> str:
    return f"{FR}/plans/{slug}"


def meta(slug: str | None) -> str:
    return f"schema_version: 2\nspec: {spec(slug) if slug else 'null'}\n"


def rows(*ids: str, cites: str = "") -> str:
    each = "".join(f"  - id: {i}\n    notes: 'seen in {cites}'\n" for i in ids)
    return f"schema_version: 2\nrows:\n{each or '  []'}\namendments: []\n"


def by_id(joined: Joined) -> dict[str, JoinedFeature]:
    return {f.id: f for f in joined.features}


def placed(feature: JoinedFeature) -> dict[str, str]:
    return {f.old.split("/", 2)[2]: f.path for f in feature.files}


def every_file(joined: Joined) -> list[str]:
    """Each old path the answer carries, in any form."""
    out: Iterable[str] = [
        *(p.old for f in joined.features for p in f.files),
        *(p.old for p in joined.shared),
        *(x.old for f in joined.features for x in f.late),
        *(x.old for x in joined.shared_late),
    ]
    return sorted(set(out))


# --- rule 1: a run starts a feature ------------------------------------------------------------


def test_a_run_its_plan_its_spec_and_what_names_them_make_one_feature() -> None:
    run, slug = "2026-12-07-feat-quiet-cutover", "2026-12-09-quiet-cutover"
    tree = (
        Tree()
        .directory(
            "feat__quiet-cutover",
            "feat/quiet-cutover",
            {
                f"{FR}/runs/{run}.yaml": cursor(
                    "feat/quiet-cutover", spec=spec(slug), plan=plan("2026-12-07-cutover")
                ),
                f"{FR}/runs/{run}.shape.md": "shape",
                f"{FR}/runs/{run}.pr-body.md": "body",
                f"{FR}/runs/{run}.stealth.json": "{}",
                f"{FR}/runs/{run}.records/deliver.yaml": "record",
                f"{FR}/usage/{run}.yaml": "usage",
                f"{plan('2026-12-07-cutover')}/_meta.yaml": meta(slug),
                f"{plan('2026-12-07-cutover')}/01.yaml": "phase",
                f"{FR}/journals/plans/2026-12-07-cutover.md": "pj",
                f"{FR}/changes/feat__quiet-cutover.yaml": "bump",
            },
            merged=SHA["a"],
        )
        .directory(
            f"moved__{slug}",
            f"moved/{slug}",
            {
                spec(slug): "the spec",
                f"{FR}/journals/specs/{slug}.md": "sj",
                f"docs/acceptance/features/{slug}.yaml": rows("r"),
            },
            merged=SHA["d"],
            base=SHA["e"],
            heads=(SHA["f"],),
            at=T0 + DAY,
        )
    )
    joined = tree.join()
    assert list(by_id(joined)) == ["2026-12-quiet-cutover"]
    feature = joined.features[0]
    assert feature.rel == "features/2026-12/quiet-cutover"
    assert placed(feature) == {
        f"{FR}/runs/{run}.yaml": "runs/quiet-cutover/run.yaml",
        f"{FR}/runs/{run}.shape.md": "runs/quiet-cutover/shape.md",
        f"{FR}/runs/{run}.pr-body.md": "runs/quiet-cutover/pr-body.md",
        f"{FR}/runs/{run}.stealth.json": "runs/quiet-cutover/heads.json",
        f"{FR}/runs/{run}.records/deliver.yaml": "runs/quiet-cutover/records/deliver.yaml",
        f"{FR}/usage/{run}.yaml": "runs/quiet-cutover/usage.yaml",
        f"{plan('2026-12-07-cutover')}/_meta.yaml": "plans/cutover/_meta.yaml",
        f"{plan('2026-12-07-cutover')}/01.yaml": "plans/cutover/01.yaml",
        f"{FR}/journals/plans/2026-12-07-cutover.md": "plans/cutover/journal.md",
        f"{FR}/changes/feat__quiet-cutover.yaml": "change.yaml",
        spec(slug): "spec.md",
        f"{FR}/journals/specs/{slug}.md": "spec-journal.md",
        f"docs/acceptance/features/{slug}.yaml": "acceptance.yaml",
    }
    # branch, base and heads are the run's directory's alone; the other part's are kept
    assert (feature.file.branch, feature.file.base) == ("feat/quiet-cutover", SHA["b"])
    assert feature.file.heads == [SHA["c"]]
    kept = feature.file.formerly
    assert kept is not None
    assert kept.features == ["feat__quiet-cutover", f"moved__{slug}"]
    assert (kept.spec, kept.plans) == (slug, {"cutover": "2026-12-07-cutover"})
    assert kept.runs == {"quiet-cutover": run}
    assert [(p.base, p.heads, p.branch, p.merged) for p in kept.merge_records] == [
        (SHA["e"], [SHA["f"]], f"moved/{slug}", SHA["d"])
    ]
    # its rows merged elsewhere than the run, and their file has its own date (§E)
    assert kept.acceptance_merged == SHA["d"]
    dates = {p.path: [v.when for v in p.versions] for p in feature.files}
    assert dates["acceptance.yaml"] == [T0 + DAY]
    assert dates["spec.md"] == dates["runs/quiet-cutover/run.yaml"] == [T0] == [feature.born]
    # both parts' merge records, the run's last
    assert [text for _, text in feature.records] == [
        f"- merged: {SHA['d']}\n- merged: {SHA['a']}\n"
    ]


@pytest.mark.parametrize("branch", ["main", "fr", "trunk"])
def test_a_run_on_the_default_branch_gives_no_branch_and_its_plans_name(branch: str) -> None:
    tree = Tree("trunk").directory(
        branch,
        branch,
        {
            f"{FR}/runs/2026-12-01-epics-kind.yaml": cursor(branch, plan=plan("2026-11-29-epics")),
            f"{plan('2026-11-29-epics')}/_meta.yaml": meta(None),
        },
    )
    (feature,) = tree.join().features
    assert (feature.id, feature.file.branch) == ("2026-12-epics", None)
    assert feature.file.formerly is not None
    assert feature.file.formerly.runs == {"epics-kind": "2026-12-01-epics-kind"}


def test_two_runs_on_the_default_branch_are_two_features() -> None:
    tree = Tree().directory(
        "main",
        "main",
        {
            f"{FR}/runs/2026-12-01-a.yaml": cursor("main"),
            f"{FR}/runs/2026-12-02-b.yaml": cursor("main"),
        },
    )
    assert list(by_id(tree.join())) == ["2026-12-a", "2026-12-b"]


def test_one_branch_with_two_runs_for_two_specs_is_two_features_with_the_whole_history() -> None:
    one, two = "2026-10-11-first", "2026-11-30-second"
    tree = Tree().directory(
        "feat__x",
        "feat/x",
        {
            f"{FR}/runs/2026-10-11-feat-x.yaml": cursor("feat/x", spec=spec(one)),
            f"{FR}/runs/2026-11-30-feat-x.yaml": cursor("feat/x", spec=spec(two)),
            spec(one): "1",
            spec(two): "2",
        },
        merged=SHA["a"],
        heads=(SHA["c"], SHA["d"]),
    )
    found = by_id(tree.join())
    assert list(found) == ["2026-10-x", "2026-11-x"]
    for feature in found.values():
        assert (feature.file.base, feature.file.heads) == (SHA["b"], [SHA["c"], SHA["d"]])
        assert feature.file.branch == "feat/x"
        assert feature.records == ((T0 + 1, f"- merged: {SHA['a']}\n"),)
        assert feature.file.formerly is not None
        assert feature.file.formerly.features == ["feat__x"]  # resolves with what is asked for
    assert placed(found["2026-11-x"])[spec(two)] == "spec.md"


def test_runs_of_one_branch_for_one_spec_share_a_feature() -> None:
    tree = Tree().directory(
        "feat__x",
        "feat/x",
        {
            f"{FR}/runs/2026-12-01-feat-x.yaml": cursor("feat/x", spec=spec("2026-12-01-x")),
            f"{FR}/runs/2026-12-03-feat-x-second.yaml": cursor("feat/x", spec=spec("2026-12-01-x")),
            spec("2026-12-01-x"): "1",
        },
    )
    (feature,) = tree.join().features
    assert feature.file.formerly is not None
    assert feature.file.formerly.runs == {
        "x": "2026-12-01-feat-x",
        "x-second": "2026-12-03-feat-x-second",
    }


def test_a_branchs_directory_with_no_run_is_still_that_branchs_feature() -> None:
    tree = (
        Tree()
        .directory("fix__a", "fix/a", {f"{FR}/changes/fix__a.yaml": "bump"}, merged=SHA["a"])
        .directory("fix__b", "fix/b", {})
    )
    found = {f.file.branch: placed(f) for f in tree.join().features}
    assert found == {"fix/a": {f"{FR}/changes/fix__a.yaml": "change.yaml"}, "fix/b": {}}


# --- rules 2 and 3: plans and specs ----------------------------------------------------------


def test_one_spec_delivered_by_three_branches_is_the_earliests_and_the_others_name_it() -> None:
    slug = "2026-09-01-big"
    tree = Tree().directory(f"moved__{slug}", f"moved/{slug}", {spec(slug): "s"}, merged=SHA["a"])
    for n, branch in enumerate(("feat/third", "feat/first", "feat/second")):
        day = {"feat/first": "02", "feat/second": "04", "feat/third": "09"}[branch]
        name = branch[5:]
        tree.directory(
            f"feat__{name}",
            branch,
            {
                f"{FR}/runs/2026-09-{day}-feat-{name}.yaml": cursor(
                    branch, spec=spec(slug), plan=plan(f"2026-09-{day}-{name}")
                ),
                f"{plan(f'2026-09-{day}-{name}')}/_meta.yaml": meta(slug),
            },
            merged=SHA["cde"[n]],
        )
    found = by_id(tree.join())
    assert {k: f.file.spec for k, f in found.items()} == {
        "2026-09-first": None,
        "2026-09-second": "2026-09-first",
        "2026-09-third": "2026-09-first",
    }
    assert [k for k, f in found.items() if spec(slug) in placed(f)] == ["2026-09-first"]


def test_a_spec_is_the_branchs_that_holds_it_even_when_an_earlier_run_delivered_it() -> None:
    slug = "2026-09-05-s"
    tree = (
        Tree()
        .directory(
            "feat__a",
            "feat/a",
            {f"{FR}/runs/2026-09-01-feat-a.yaml": cursor("feat/a", spec=spec(slug))},
        )
        .directory(
            "feat__b",
            "feat/b",
            {
                f"{FR}/runs/2026-09-05-feat-b.yaml": cursor("feat/b", spec=spec(slug)),
                spec(slug): "s",
            },
        )
    )
    found = by_id(tree.join())
    assert (found["2026-09-b"].file.spec, found["2026-09-a"].file.spec) == (None, "2026-09-b")


def test_a_spec_joins_the_run_whose_plan_names_it() -> None:
    slug = "2026-09-05-s"
    tree = (
        Tree()
        .directory(
            "feat__a",
            "feat/a",
            {f"{FR}/runs/2026-09-06-feat-a.yaml": cursor("feat/a", plan=plan("2026-09-06-p"))},
        )
        .directory("moved__p", "moved/p", {f"{plan('2026-09-06-p')}/_meta.yaml": meta(slug)})
        .directory("moved__s", "moved/s", {spec(slug): "s"})
    )
    (feature,) = tree.join().features
    assert sorted(placed(feature).values()) == ["plans/p/_meta.yaml", "runs/a/run.yaml", "spec.md"]


def test_a_plan_no_run_recorded_joins_the_feature_of_its_spec() -> None:
    """Two plans of a spec nobody started: one feature, with no branch."""
    slug = "2026-05-01-idea"
    tree = Tree().directory(f"moved__{slug}", f"moved/{slug}", {spec(slug): "s"}, merged=SHA["a"])
    for name in ("2026-05-02-part-one", "2026-05-03-part-two"):
        tree.directory(f"moved__{name}", f"moved/{name}", {f"{plan(name)}/_meta.yaml": meta(slug)})
    (feature,) = tree.join().features
    assert (feature.id, feature.file.branch) == ("2026-05-idea", None)
    assert feature.file.formerly is not None
    assert feature.file.formerly.plans == {
        "part-one": "2026-05-02-part-one",
        "part-two": "2026-05-03-part-two",
    }
    assert feature.file.formerly.features[0] == f"moved__{slug}"


# --- rule 6: what nothing joined ---------------------------------------------------------------


def test_a_plan_a_spec_and_a_fragment_nothing_joined_are_features_of_their_own() -> None:
    tree = Tree()
    for slug, rel in (
        ("2026-04-10-lone-plan", f"{plan('2026-04-10-lone-plan')}/_meta.yaml"),
        ("2026-04-11-lone-spec", spec("2026-04-11-lone-spec")),
        ("2026-04-12-lone-rows", "docs/acceptance/features/2026-04-12-lone-rows.yaml"),
    ):
        tree.directory(f"moved__{slug}", f"moved/{slug}", {rel: f"{meta(None)}# {slug}"})
    assert list(by_id(tree.join())) == [
        "2026-04-lone-plan",
        "2026-04-lone-rows",
        "2026-04-lone-spec",
    ]


def test_a_journal_whose_name_has_no_date_is_of_the_month_of_its_first_entry() -> None:
    begun = "# J\n\n<!-- fr:journal kind=decision scope=spec id=a created=2026-09-23T10:00:00 -->\n"
    tree = Tree().directory("moved__rules", "moved/rules", {f"{FR}/journals/specs/rules.md": begun})
    assert list(by_id(tree.join())) == ["2026-09-rules"]


def test_a_spec_journal_with_no_spec_joins_a_feature_of_its_name_and_month_else_is_its_own() -> (
    None
):
    tree = Tree().directory(
        "feat__reports",
        "feat/reports",
        {f"{FR}/runs/2026-11-02-feat-reports.yaml": cursor("feat/reports")},
    )
    for name in ("reports", "alone"):  # no date in the name: the month of its first commit
        tree.directory(f"moved__{name}", f"moved/{name}", {f"{FR}/journals/specs/{name}.md": name})
    found = by_id(tree.join())
    assert placed(found["2026-11-reports"])[f"{FR}/journals/specs/reports.md"] == "spec-journal.md"
    assert placed(found["2026-11-alone"]) == {f"{FR}/journals/specs/alone.md": "spec-journal.md"}
    assert found["2026-11-alone"].file.formerly is not None
    assert found["2026-11-alone"].file.formerly.spec == "alone"


# --- rule 5: debug journals ---------------------------------------------------------------------


def test_a_debug_journal_joins_the_run_that_names_it_else_its_name_and_month_else_is_alone() -> (
    None
):
    journal = f"{FR}/journals/debug"
    tree = (
        Tree()
        .directory(
            "fix__a",
            "fix/a",
            {
                f"{FR}/runs/2026-11-01-fix-a.yaml": cursor(
                    "fix/a", debug=f"{OLD}/journals/debug/2026-11-01-odd-name.md"
                )
            },
        )
        .directory("fix__b", "fix/b", {f"{FR}/runs/2026-11-01-fix-b.yaml": cursor("fix/b")})
    )
    for slug in ("2026-11-01-odd-name", "2026-11-20-b", "2026-10-20-b"):
        tree.directory(f"moved__{slug}", f"moved/{slug}", {f"{journal}/{slug}.md": slug})
    tree.directory("moved__repo", "moved/repo", {f"{FR}/debugging/2026-06-21-note.md": "n"})
    found = by_id(tree.join())
    assert placed(found["2026-11-a"])[f"{journal}/2026-11-01-odd-name.md"] == "debug/odd-name.md"
    assert placed(found["2026-11-b"])[f"{journal}/2026-11-20-b.md"] == "debug/b.md"
    assert placed(found["2026-10-b"]) == {f"{journal}/2026-10-20-b.md": "debug/b.md"}
    note = found["2026-06-note"]
    assert placed(note) == {f"{FR}/debugging/2026-06-21-note.md": "debug/note.md"}
    assert note.file.formerly is not None
    assert note.file.formerly.paths == {f"{FR}/debugging/2026-06-21-note.md": "debug/note.md"}
    assert note.file.formerly.debug == {}
    assert found["2026-11-a"].file.formerly is not None
    assert found["2026-11-a"].file.formerly.debug == {"odd-name": "2026-11-01-odd-name"}


# --- rules 4 and 7: evidence, and what belongs to no feature ------------------------------------


def test_evidence_goes_with_the_row_that_cites_it_else_to_repo() -> None:
    seen = "docs/acceptance/evidence"
    slug = "2026-11-01-s"
    tree = (
        Tree()
        .directory(
            f"moved__{slug}",
            f"moved/{slug}",
            {
                spec(slug): "s",
                f"docs/acceptance/features/{slug}.yaml": rows("mine", cites=f"{seen}/a.md"),
            },
            merged=SHA["d"],
        )
        .directory(
            "moved__legacy",
            "moved/legacy",
            {
                "docs/acceptance/features/legacy.yaml": rows("old", cites=f"{seen}/b.md").replace(
                    "amendments: []", f"amendments:\n  - row: mine\n    why: see {seen}/folder"
                )
            },
            merged=SHA["e"],
        )
        .directory(
            "moved__repo",
            "moved/repo",
            {
                f"{seen}/a.md": "a",
                f"{seen}/b.md": "b",
                f"{seen}/c.md": "c",
                f"{seen}/folder/x.json": "x",
            },
        )
    )
    joined = tree.join()
    (feature,) = joined.features
    assert feature.file.formerly is not None
    assert feature.file.formerly.paths == {
        f"{seen}/a.md": "evidence/a.md",
        f"{seen}/folder/x.json": "evidence/folder/x.json",
    }
    assert feature.file.formerly.features == [f"moved__{slug}"]
    assert [p.path for p in joined.shared] == [
        "repo/evidence/b.md",
        "repo/evidence/c.md",
        "repo/legacy-acceptance.yaml",
    ]
    assert joined.formerly.paths == {
        f"{seen}/b.md": "evidence/b.md",
        f"{seen}/c.md": "evidence/c.md",
    }
    assert joined.formerly.acceptance_merged == SHA["e"]


def test_what_belongs_to_no_feature_goes_to_repo_and_epics_to_theirs() -> None:
    tree = Tree().directory(
        "moved__repo",
        "moved/repo",
        {
            f"{FR}/audits/2026-10-06-a.md": "1",
            f"{FR}/implemented/audits/2026-04-14-b.md": "2",
            f"{FR}/brainstorms/2026-04-22-c.md": "3",
            f"{FR}/plans/2026-04-11-d.md.v1-archive": "4",
            f"{FR}/archived-plans/2026-03-11-e.md": "5",
            f"{FR}/plans/.gitkeep": "",
        },
    )
    tree.file("README.md", "r").file(f"epics/{FR}/epics/big.md", "e")
    tree.file(f"epics/{FR}/journals/epics/big.md", "j")
    tree.file("epics/closed.yaml", "- epic: big\n  closed: '2026-12-01'\n")
    joined = tree.join()
    assert joined.features == ()
    assert [p.path for p in joined.shared] == [
        "README.md",
        "epics/big/epic.md",
        "epics/big/journal.md",
        "repo/audits/2026-04-14-b.md",
        "repo/audits/2026-10-06-a.md",
        "repo/brainstorms/2026-04-22-c.md",
        "repo/old-plans/2026-03-11-e.md",
        "repo/old-plans/2026-04-11-d.md.v1-archive",
    ]
    assert joined.closed == (
        (T0, "epics/big/closed.yaml", "- epic: big\n  closed: '2026-12-01'\n"),
    )


# --- rule 8 --------------------------------------------------------------------------------------


def test_every_file_no_rule_covers_is_named_and_nothing_is_joined() -> None:
    tree = (
        Tree()
        .directory(
            "moved__x",
            "moved/x",
            {
                f"{FR}/odd.txt": "1",
                f"{FR}/journals/plans/2026-12-01-gone.md": "2",
                f"{FR}/usage/2026-12-01-gone.yaml": "3",
                f"{FR}/plans/flat.md": "4",
                f"{FR}/specs/2026-12-01-fine-design.md": "5",
            },
        )
        .file("stray/file.md", "6")
        .file("features/loose", "7")
        .file("ledger/moved__x/odd", "8")
    )
    with pytest.raises(JoinError) as e:
        tree.join()
    said = str(e.value)
    for name in (
        f"features/moved__x/{FR}/odd.txt",
        "2026-12-01-gone.md",
        "2026-12-01-gone.yaml",
        "plans/flat.md",
        "stray/file.md",
        "features/loose",
        "ledger/moved__x/odd",
    ):
        assert name in said
    assert "fine" not in said and len(e.value.reasons) == 7


def test_two_files_with_one_place_are_refused_naming_both() -> None:
    slug = "2026-12-01-s"
    tree = (
        Tree()
        .directory(
            "moved__a",
            "moved/a",
            {f"{FR}/specs/{slug}-design.md": "1", f"{FR}/specs/{slug}.md": "2"},
        )
        .directory("moved__b", "moved/b", {"docs/acceptance/features/legacy.yaml": "1"})
        .directory("moved__c", "moved/c", {"docs/acceptance/features/legacy.yaml": "2"})
    )
    with pytest.raises(JoinError, match=r"moved__c.*moved__b.*has the same place"):
        tree.join()


# --- after the merge -----------------------------------------------------------------------------


def test_a_frozen_file_that_changed_later_keeps_its_place_and_its_later_version_goes_after() -> (
    None
):
    run, name = "2026-12-01-feat-x", "2026-12-01-p"
    later = [(T0, "one"), (T0 + DAY, "two")]
    tree = Tree().directory(
        "feat__x",
        "feat/x",
        {
            f"{FR}/runs/{run}.yaml": [
                (T0, cursor("feat/x", plan=plan(name))),
                (T0 + DAY, cursor("feat/x", plan=plan(name)) + "x: 1\n"),
            ],
            f"{FR}/usage/{run}.yaml": later,
            f"{FR}/journals/plans/{name}.md": later,
            f"{plan(name)}/_meta.yaml": meta(None),
        },
        merged=SHA["a"],
    )
    joined = tree.join()
    (feature,) = joined.features
    in_place = {p.path: p.versions for p in feature.files}
    assert in_place["runs/x/usage.yaml"] == (Version(T0, blob("one")),)
    assert in_place["plans/p/journal.md"] == (Version(T0, blob("one")),)
    assert {x.path: (x.how, x.versions, x.frozen) for x in feature.late if x.how == "journal"} == {
        "after-merge/plan-journal-p.md": (
            "journal",
            (Version(T0 + DAY, blob("two")),),
            blob("one"),
        ),
    }
    assert {x.path for x in feature.late} == {
        "after-merge/plan-journal-p.md",
        "after-merge/usage/x.yaml",
        "after-merge/late/runs/x/run.yaml",
    }
    assert joined.late() == [f"features/feat__x/{FR}/runs/{run}.yaml"]


def test_a_file_that_came_after_the_merge_takes_the_version_its_first_directory_froze() -> None:
    """The quiet cut-over's own spec: written in the branch's directory after its merge, with the
    version it was frozen at in the directory it came from."""
    slug = "2026-12-01-s"
    tree = (
        Tree()
        .directory(
            "feat__x",
            "feat/x",
            {
                f"{FR}/runs/2026-12-01-feat-x.yaml": cursor("feat/x", spec=spec(slug)),
                spec(slug): [(T0 + DAY, "newest")],
                f"{FR}/journals/specs/2026-12-01-s.md": [
                    (T0 + DAY, "first"),
                    (T0 + 2 * DAY, "second"),
                ],
            },
            merged=SHA["a"],
        )
        .directory(
            f"moved__{slug}", f"moved/{slug}", {}, merged=SHA["d"], gone={spec(slug): "frozen"}
        )
    )
    (feature,) = [f for f in tree.join().features if f.file.branch]
    in_place = {p.path: p.versions for p in feature.files}
    assert in_place["spec.md"] == (Version(T0, blob("frozen")),)
    assert in_place["spec-journal.md"] == (Version(T0, blob("first")),)
    assert {x.path for x in feature.late} == {
        "after-merge/late/spec.md",
        "after-merge/spec-journal.md",
    }


def test_rows_first_written_after_the_merge_do_not_count_as_merged_with_it() -> None:
    slug = "2026-12-01-s"
    tree = Tree().directory(
        "feat__x",
        "feat/x",
        {
            f"{FR}/runs/2026-12-01-feat-x.yaml": cursor("feat/x", spec=spec(slug)),
            spec(slug): "s",
            f"docs/acceptance/features/{slug}.yaml": [(T0 + DAY, rows("r"))],
        },
        merged=SHA["a"],
    )
    (feature,) = tree.join().features
    dates = {p.path: [v.when for v in p.versions] for p in feature.files}
    assert dates["acceptance.yaml"] == [T0 + DAY]
    assert feature.file.formerly is not None and feature.file.formerly.acceptance_merged is None


def test_what_was_recorded_after_the_merge_goes_to_the_feature_that_has_what_it_names() -> None:
    slug, run, name = "2026-12-01-s", "2026-12-01-feat-x", "2026-12-01-p"
    tree = (
        Tree()
        .directory(
            "feat__x",
            "feat/x",
            {
                f"{FR}/runs/{run}.yaml": cursor("feat/x", spec=spec(slug), plan=plan(name)),
                f"{plan(name)}/_meta.yaml": meta(slug),
            },
            merged=SHA["a"],
        )
        .directory(
            f"moved__{slug}",
            f"moved/{slug}",
            {spec(slug): "s", f"docs/acceptance/features/{slug}.yaml": rows("r")},
            merged=SHA["d"],
        )
        .directory(
            "feat__x",
            "feat/x",
            {
                "gate-passes.yaml": "g",
                f"{FR}/journals/specs/{slug}.md": "sj",
                f"{FR}/journals/plans/{name}.md": "pj",
                f"{FR}/usage/{run}.yaml": "u",
            },
            top="ledger",
        )
        .directory(
            f"moved__{slug}",
            None,
            {f"docs/acceptance/features/{slug}.yaml": "amended"},
            top="ledger",
        )
    )
    (feature,) = tree.join().features
    assert {x.old.split("/", 2)[2]: x.path for x in feature.late} == {
        "gate-passes.yaml": "after-merge/gate-passes.yaml",
        f"{FR}/journals/specs/{slug}.md": "after-merge/spec-journal.md",
        f"{FR}/journals/plans/{name}.md": "after-merge/plan-journal-p.md",
        f"{FR}/usage/{run}.yaml": "after-merge/usage/x.yaml",
        f"docs/acceptance/features/{slug}.yaml": "after-merge/acceptance.yaml",
    }


def test_the_files_of_an_unmerged_feature_keep_every_version_in_place() -> None:
    tree = Tree().directory(
        "feat__x",
        "feat/x",
        {
            f"{FR}/runs/2026-12-01-feat-x.yaml": [
                (T0, cursor("feat/x")),
                (T0 + 5, cursor("feat/x")),
            ]
        },
    )
    (feature,) = tree.join().features
    assert [len(p.versions) for p in feature.files] == [2] and feature.late == ()


# --- what is gone, what is there twice ----------------------------------------------------------


def test_a_merged_file_that_is_gone_is_lost_only_when_no_copy_arrived_anywhere() -> None:
    slug, name = "2026-12-01-s", "2026-12-01-p"
    journal, step = f"{FR}/journals/plans/{name}.md", f"{FR}/runs/r.records/s.yaml"
    gone = {spec(slug): "s", f"{plan(name)}/01.yaml": "p", journal: "j", step: "r",
            f"{FR}/runs/r.yaml": "c", "docs/acceptance/features/a.yaml": "rows"}  # fmt: skip
    archived = f"{FR}/implemented/specs/{slug}-design.md"
    tree = (
        Tree()
        .directory("feat__x", "feat/x", {}, merged=SHA["a"], gone=gone)
        .directory("feat__y", "feat/y", {}, merged=SHA["a"], at=T0 + DAY, gone={journal: "later"})
        .directory("feat__z", "feat/z", {f"{plan(name)}/01.yaml": "moved", archived: "s"})
    )
    assert lost(tree.dirs.values(), {f.path for f in tree.files}) == [
        ("feat__x", "docs/acceptance/features/a.yaml"), ("feat__x", f"{FR}/runs/r.yaml"),
        ("feat__y", journal),
    ]  # fmt: skip
    (open_,) = Tree().directory("feat__x", "feat/x", {}, gone=gone).dirs.values()
    assert lost([replace(open_, frozen_at=None)], set()) == []


def test_every_old_path_of_equal_copies_is_kept() -> None:
    """The same audit, live in one directory and archived in another."""
    live, filed = f"{FR}/audits/z.md", f"{FR}/implemented/audits/z.md"
    tree = (
        Tree()
        .directory("feat__x", "feat/x", {live: "same"})
        .directory("feat__y", "feat/y", {filed: "same"})
    )
    joined = tree.join()
    assert [p.path for p in joined.shared] == ["repo/audits/z.md"]
    assert joined.formerly.paths == {live: "audits/z.md", filed: "audits/z.md"}
    tree.directory("feat__w", "feat/w", {live: "another"})
    with pytest.raises(JoinError, match="feat__x/.*has the same place, repo/audits/z.md"):
        tree.join()


def test_the_old_switch_leaves_the_root_and_keeps_its_path() -> None:
    joined = Tree().file("settings.yaml", "schema: 1\n").file("README.md", "r").join()
    assert [(p.old, p.path) for p in joined.shared] == [
        ("README.md", "README.md"), ("settings.yaml", "repo/settings.yaml")]  # fmt: skip
    assert joined.formerly.paths == {"settings.yaml": "settings.yaml"}


def test_a_directory_that_held_only_what_is_no_features_is_kept_with_what_it_recorded() -> None:
    legacy = {"docs/acceptance/features/legacy.yaml": rows("r")}
    tree = (
        Tree()
        .directory("moved__legacy", "moved/legacy", legacy, merged=SHA["a"])
        .directory("moved__empty", None, {}, base=None, heads=())
        .directory("feat__x", "feat/x", {f"{FR}/audits/z.md": "z"})
    )
    kept = tree.join().formerly
    assert kept.features == ["moved__empty", "moved__legacy"] and kept.acceptance_merged == SHA["a"]
    (part,) = kept.merge_records
    assert (part.branch, part.base, part.heads, part.merged) == (
        "moved/legacy", SHA["b"], [SHA["c"]], SHA["a"])  # fmt: skip
    assert parse_repo_formerly(render_repo_formerly(kept)) == kept


def test_one_ledger_file_of_two_is_kept_only_when_they_are_equal() -> None:
    run, usage = "2026-12-01-feat-x", f"{FR}/usage/2026-12-01-feat-x.yaml"
    tree = (
        Tree()
        .directory("feat__x", "feat/x", {f"{FR}/runs/{run}.yaml": cursor("feat/x")},
                   merged=SHA["a"])
        .directory("moved__x", None, {}, base=None, heads=())
        .directory("feat__x", None, {usage: "usd"}, top="ledger", at=T0 + DAY)
        .directory("moved__x", None, {usage: "usd"}, top="ledger", at=T0 + 2 * DAY)
    )  # fmt: skip
    (late,) = next(f for f in tree.join().features if f.file.branch).late
    assert (late.old, late.path) == (f"ledger/feat__x/{usage}", "after-merge/usage/x.yaml")
    tree.files.pop()
    tree.directory("moved__x", None, {usage: "other"}, top="ledger")
    with pytest.raises(JoinError, match="ledger/feat__x/.*ledger/moved__x/.*has the same place"):
        tree.join()


def test_a_usage_file_recorded_later_keeps_the_place_of_the_one_the_directory_grew() -> None:
    run, usage = "2026-12-01-feat-x", f"{FR}/usage/2026-12-01-feat-x.yaml"
    tree = (
        Tree()
        .directory("feat__x", "feat/x", {f"{FR}/runs/{run}.yaml": cursor("feat/x"),
                                         usage: [(T0, "1"), (T0 + DAY, "2")]}, merged=SHA["a"])
        .directory("feat__x", None, {usage: "3"}, top="ledger", at=T0 + 2 * DAY)
    )  # fmt: skip
    (feature,) = tree.join().features
    assert {x.path: [v.blob for v in x.versions] for x in feature.late} == {
        "after-merge/late/runs/x/usage.yaml": [blob("2")],
        "after-merge/usage/x.yaml": [blob("3")],
    }


def test_of_two_directories_that_froze_a_file_the_one_that_merged_last_gives_its_version() -> None:
    slug = "2026-12-01-s"
    tree = Tree().directory("feat__x", "feat/x", {
        f"{FR}/runs/2026-12-01-feat-x.yaml": cursor("feat/x", spec=spec(slug)),
        spec(slug): [(T0 + 9 * DAY, "newest")]}, merged=SHA["a"])  # fmt: skip
    for n, text in ((3, "last"), (1, "first")):
        tree.directory(f"moved__{n}", f"moved/{n}", {}, merged=SHA["d"], at=T0 + n * DAY,
                       gone={spec(slug): text})  # fmt: skip
    (feature,) = [f for f in tree.join().features if f.file.branch]
    assert {p.path: p.versions[0].blob for p in feature.files}["spec.md"] == blob("last")


def test_only_what_follows_the_last_time_a_file_was_as_it_froze_came_later() -> None:
    usage = f"{FR}/usage/2026-12-01-feat-x.yaml"
    tree = Tree().directory("feat__x", "feat/x", {
        f"{FR}/runs/2026-12-01-feat-x.yaml": cursor("feat/x"),
        usage: [(T0 - DAY, "1"), (T0 - 60, "0"), (T0, "1"), (T0 + DAY, "2")]},
        merged=SHA["a"])  # fmt: skip
    (feature,) = tree.join().features
    (late,) = feature.late
    assert [v.blob for v in late.versions] == [blob("2")]


def test_a_copy_of_a_spec_met_first_does_not_take_the_place_of_the_builders_own() -> None:
    slug = "2026-09-05-s"
    tree = (
        Tree()
        .directory("adir", None, {spec(slug): "older"}, base=None, heads=())
        .directory("feat__b", "feat/b", {
            f"{FR}/runs/2026-09-05-feat-b.yaml": cursor("feat/b", spec=spec(slug)),
            spec(slug): "mine"})
    )  # fmt: skip
    found = {f.file.branch: f for f in tree.join().features}
    assert {p.old for p in found["feat/b"].files if p.path == "spec.md"} == {
        f"features/feat__b/{spec(slug)}"}  # fmt: skip
    assert {p.old for p in found[None].files} == {f"features/adir/{spec(slug)}"}


def test_evidence_that_two_features_cite_is_the_first_ones() -> None:
    at, tree = "docs/acceptance", Tree()
    for name in ("b", "a"):
        tree.directory(f"feat__{name}", f"feat/{name}", {
            f"{FR}/runs/2026-12-01-feat-{name}.yaml": cursor(f"feat/{name}"),
            f"{at}/features/{name}.yaml": rows(name, cites=f"{at}/evidence/e.md")})  # fmt: skip
    tree.directory("moved__e", "moved/e", {f"{at}/evidence/e.md": "e"})
    found = by_id(tree.join())
    assert f"{at}/evidence/e.md" in placed(found["2026-12-a"])
    assert f"{at}/evidence/e.md" not in placed(found["2026-12-b"])


@pytest.mark.parametrize(
    ("path", "has"),
    [
        ("README.md", True), ("settings.yaml", True), ("notes.md", False), (".DS_Store", False),
        ("epics/closed.yaml", True), (f"epics/{FR}/epics/big.md", True), ("epics/x.md", False),
        ("features/feat__x/OWNER", True), ("ledger/feat__x/OWNER", False),
        ("ledger/feat__x/gate-passes.yaml", True), ("features/feat__x/gate-passes.yaml", False),
        (f"features/feat__x/{FR}/specs/s.md", True), (f"features/feat__x/{FR}/epics/e.md", False),
        (f"features/feat__x/{FR}/plans/.gitkeep", True), ("features/feat__x/a\nb", False),
        ("features/feat__x", False), ("features/../x", False),
    ],
)  # fmt: skip
def test_a_name_tells_whether_a_rule_covers_the_file_and_join_agrees(path: str, has: bool) -> None:
    assert covered(path) is has
    tree = Tree().directory("feat__x", "feat/x", {f"{FR}/runs/r.yaml": cursor("feat/x")})
    tree.file(path, "[]\n" if path.endswith("closed.yaml") else "")
    said = ""
    try:
        tree.join()
    except JoinError as e:
        said = str(e)
    assert bool(said) is not has, said


# --- names ---------------------------------------------------------------------------------------


def test_names_that_clash_are_given_in_an_order_that_does_not_depend_on_the_input() -> None:
    def build(order: list[str]) -> Tree:
        tree = Tree()
        for branch in order:
            fid = branch.replace("/", "__")
            day = {"feat/x": "01", "fix/x": "02", "feat/X": "03"}[branch]
            slug = f"2026-12-{day}-{branch.replace('/', '-')}"
            tree.directory(fid, branch, {f"{FR}/runs/{slug}.yaml": cursor(branch)})
        return tree

    one = build(["feat/x", "fix/x", "feat/X"]).join()
    assert one == build(["feat/X", "fix/x", "feat/x"]).join()
    found = {f.file.branch: (f.id, [p.path for p in f.files]) for f in one.features}
    # ids that differ by case alone are one on some disks, and a run's id names no other feature
    assert found == {
        "feat/x": ("2026-12-x", ["runs/x/run.yaml"]),
        "fix/x": ("2026-12-x-2", ["runs/x-2/run.yaml"]),
        "feat/X": ("2026-12-X-3", ["runs/X-3/run.yaml"]),
    }


def test_a_new_id_is_never_an_old_one() -> None:
    tree = (
        Tree()
        .directory("2026-12-x", "2026-12-x", {f"{FR}/changes/2026-12-x.yaml": "c"})
        .directory("feat__x", "feat/x", {f"{FR}/runs/2026-12-01-feat-x.yaml": cursor("feat/x")})
    )
    assert "2026-12-x" not in by_id(tree.join())


# --- input from whoever can push -----------------------------------------------------------------


BOMB = "a: &a [x, x, x, x, x, x, x, x, x]\n" + "".join(
    f"{c}: &{c} [{', '.join([f'*{b}'] * 9)}]\n" for b, c in zip("abcdefghijk", "bcdefghijkl")
)
"""Some hundred bytes that a walk of every path, or `str()`, makes 9 ** 12 nodes of."""
DEEP = "x: " + "[" * 100_000 + "]" * 100_000


@pytest.mark.parametrize("text", ["steps: [1]\nbranch: 3\n", "", "steps:\n  s: 1\n"])
def test_a_cursor_that_names_nothing_stays_with_its_branch(text: str) -> None:
    run = f"{FR}/runs/2026-12-01-feat-x.yaml"
    (feature,) = Tree().directory("feat__x", "feat/x", {run: text}).join().features
    assert (feature.file.branch, placed(feature)) == ("feat/x", {run: "runs/x/run.yaml"})


BAD = {
    "unclosed": "[", "no mapping": "x", "itself": "a: &a [*a]", "bomb": BOMB, "deep": DEEP,
    "no date": "started: 2026-13-45\n", "tag": "a: !!python/name:os.system\n",
    "unhashable": "? [a]\n: b\n", "long": "a: " + "x" * 5_000_000,
}  # fmt: skip


@pytest.mark.parametrize("text", BAD.values(), ids=BAD)
@pytest.mark.parametrize(
    "rel", [f"{FR}/runs/2026-12-01-feat-x.yaml", f"{FR}/plans/2026-12-01-p/_meta.yaml"]
)
def test_a_file_that_names_others_and_cannot_be_read_is_refused_by_name(
    rel: str, text: str
) -> None:
    with pytest.raises(JoinError) as refused:
        Tree().directory("feat__x", "feat/x", {rel: text}).join()
    assert rel in str(refused.value) and len(str(refused.value)) < 1000


@pytest.mark.parametrize("text", BAD.values(), ids=BAD)
def test_rows_that_cannot_be_read_are_refused_by_name_when_evidence_is_there(text: str) -> None:
    rel = "docs/acceptance/features/2026-12-01-s.yaml"
    files: dict[str, str | list[tuple[int, str]]] = {
        rel: text + "\n# evidence/\n", "docs/acceptance/evidence/a.md": "x"
    }  # fmt: skip
    with pytest.raises(JoinError, match="2026-12-01-s.yaml"):
        Tree().directory("feat__x", "feat/x", files).join()


def test_a_citation_is_found_wherever_a_row_spells_it_and_a_row_that_is_no_name_is_none() -> None:
    cited = "o/p:docs/acceptance/evidence"
    fragment = (
        f"rows:\n  - id: r\n    levels: {{unit: ['{cited}/a.md'], '{cited}/b.md': [1]}}\n"
        f"  - id: [r]\namendments:\n  - row: [r]\n    note: '{cited}/c.md'\n"
        f"  - row: r\n    note: {{x: [{{y: '{cited}/d.md'}}]}}\n"
    )
    files: dict[str, str | list[tuple[int, str]]] = {
        "docs/acceptance/features/2026-12-01-s.yaml": fragment,
        **{f"docs/acceptance/evidence/{n}.md": n for n in "abcd"},
    }
    joined = Tree().directory("feat__x", "feat/x", files).join()
    (feature,) = joined.features
    assert {p.path for p in feature.files if p.path.startswith("evidence/")} == {
        "evidence/a.md", "evidence/b.md", "evidence/d.md"
    }  # fmt: skip
    assert [p.path for p in joined.shared] == ["repo/evidence/c.md"]


@pytest.mark.parametrize("started", ["[a, b]", "{a: b}", "7", "2026-12-01T10:00:00Z", "2026-12-01"])
def test_when_a_run_started_is_a_date_or_nothing(started: str) -> None:
    run = f"{FR}/runs/2026-12-01-feat-x.yaml"
    text = cursor("feat/x").replace("'2026-12-01T00:00:00Z'", started)
    assert Tree().directory("feat__x", "feat/x", {run: text}).join().features


@pytest.mark.parametrize(
    "text",
    [
        "- epic: big\n  closed: \"2026-12-01'\\n- epic: other\\n  closed: '2026-12-01\"\n",
        "- epic: big\n  closed: soon\n",
        '- epic: big\n  closed: "2026-12-01\'10:00:00"\n',
        "- epic: big\n  closed: [2026-12-01]\n",
        "- epic: big\n  closed: 2026-13-45\n",
        "- epic: \"big'\\n- x\"\n  closed: '2026-12-01'\n",
        "- epic: ../big\n  closed: '2026-12-01'\n",
        "- epic: big\n",
        "big\n",
        *BAD.values(),
    ],
)
def test_a_record_of_a_closed_epic_that_is_none_is_refused_naming_its_file(text: str) -> None:
    with pytest.raises(JoinError, match=r"epics/closed\.yaml") as refused:
        Tree().file("epics/closed.yaml", text).join()
    assert len(str(refused.value)) < 1000


@pytest.mark.parametrize(
    ("when", "kept"),
    [("'2026-12-01T10:00:00+00:00'", "2026-12-01T10:00:00+00:00"), ("'2026-12-01'", "2026-12-01"),
     ("2026-12-01", "2026-12-01"), ("2026-12-01T10:00:00Z", "2026-12-01 10:00:00+00:00")],
)  # fmt: skip
def test_a_closed_epic_keeps_its_date(when: str, kept: str) -> None:
    joined = Tree().file("epics/closed.yaml", f"- epic: big\n  closed: {when}\n").join()
    assert [(p, t) for _, p, t in joined.closed] == [
        ("epics/big/closed.yaml", f"- epic: big\n  closed: '{kept}'\n")
    ]


@pytest.mark.parametrize(
    "rel",
    [f"{FR}/debugging/a\\b.md", "docs/acceptance/evidence/a\\b.md",
     f"{FR}/plans/2026-12-01-p/a\\b.md", "docs/acceptance/evidence/a\0b.md"],
)  # fmt: skip
@pytest.mark.parametrize("directory", ["feat__x", "moved__repo"])
def test_a_name_the_clean_layout_would_not_read_is_refused(rel: str, directory: str) -> None:
    tree = Tree().directory(directory, directory.replace("__", "/"), {rel: "x"})
    with pytest.raises(JoinError, match="cannot be trusted"):
        tree.join()


def test_merge_records_that_cannot_be_read_are_refused_and_never_take_anothers_along() -> None:
    def of(text: str) -> Joined:
        run, slug = "2026-12-01-feat-x", "2026-12-02-s"
        tree = Tree().directory("feat__x", "feat/x", {f"{FR}/runs/{run}.yaml":
                                cursor("feat/x", spec=spec(slug))}, merged=SHA["a"])  # fmt: skip
        tree.directory("moved__s", "moved/s", {spec(slug): "s"}, merged=SHA["d"])
        tree.dirs["moved__s"] = replace(tree.dirs["moved__s"], records=((T0, text),))
        return tree.join()

    (feature,) = of(f"- merged: {SHA['d']}\n  closeout: true").features
    assert [r["merged"] for r in yaml.safe_load(feature.records[-1][1])] == [SHA["d"], SHA["a"]]
    for bad in (*BAD.values(), "a: b\n", f"[{{merged: {SHA['d']}}}]\n", "- merged: x\n...\n"):
        with pytest.raises(JoinError, match=r"moved__s/merged\.yaml"):
            of(bad)


def test_a_merge_record_of_its_own_that_cannot_be_read_is_refused() -> None:
    tree = Tree().directory("feat__x", "feat/x", {}, merged=SHA["a"])
    tree.dirs["feat__x"] = replace(tree.dirs["feat__x"], records=((T0, "- merged: ["),))
    with pytest.raises(JoinError, match=r"feat__x/merged\.yaml"):
        tree.join()


def test_what_is_written_for_each_feature_reads_back_without_a_problem() -> None:
    """Every `feature.yaml` and `repo/formerly.yaml`, whatever the old names are."""
    odd = "caf\u00e9 \u2028'\"#: {x}"
    run = "2026-12-01-feat-x"
    tree = Tree().directory("feat__x", "feat/x", {
        f"{FR}/runs/{run}.yaml": cursor("feat/x", plan=plan("2026-12-01-p")),
        f"{FR}/plans/2026-12-01-p/{odd}.md": "x",
        f"{FR}/debugging/2026-12-01-x.md": "n"})  # fmt: skip
    tree.directory("moved__repo", "moved/repo", {
        f"docs/acceptance/evidence/{odd}.md": "x", f"{FR}/brainstorms/{odd}.md": "x"})  # fmt: skip
    joined = tree.join()
    for feature in joined.features:
        assert problems_of(render_feature(feature.file)) == (feature.file, [])
    assert len(joined.formerly.paths) == 2
    assert parse_repo_formerly(render_repo_formerly(joined.formerly)) == joined.formerly


def test_a_feature_file_longer_than_readers_take_is_refused() -> None:
    heads = tuple(hashlib.sha1(b"%d" % n).hexdigest() for n in range(7000))
    tree = Tree().directory("feat__x", "feat/x", {}, heads=heads)
    with pytest.raises(JoinError, match="feat__x.*longer"):
        tree.join()


@pytest.mark.parametrize("branch", ["../../etc", "a..b", "-x", "x.lock", "a b", "@{u}", "///"])
def test_a_branch_that_cannot_be_one_names_no_feature(branch: str) -> None:
    run = f"{FR}/runs/2026-12-01-feat-x.yaml"
    tree = Tree().directory("feat__x", branch, {run: cursor(f"'{branch}'")})
    (feature,) = tree.join().features
    assert (feature.file.branch, feature.rel) == (None, "features/2026-12/feat-x")


def test_text_where_a_commit_belongs_is_not_kept_as_one() -> None:
    tree = Tree().directory(
        "feat__x", "feat/x", {}, base="HEAD~1", heads=("--all", SHA["c"], SHA["c"])
    )
    (feature,) = tree.join().features
    assert (feature.file.base, feature.file.heads) == (None, [SHA["c"]])


def test_an_old_name_that_cannot_be_kept_is_refused_naming_its_file() -> None:
    tree = Tree().directory("moved__x", "moved/x", {f"{FR}/specs/2026-12-01-a b-design.md": "s"})
    with pytest.raises(JoinError, match="a b-design.md"):
        tree.join()


@pytest.mark.parametrize("path", ["features/../x", "features/feat__x/.git/config", "features//x"])
def test_a_path_that_would_leave_the_tree_is_refused(path: str) -> None:
    with pytest.raises(JoinError, match="cannot be trusted"):
        Tree().directory("feat__x", "feat/x", {}).file(path, "x").join()


def test_everything_given_is_carried() -> None:
    run, slug = "2026-12-07-feat-q", "2026-12-09-q"
    tree = (
        Tree()
        .directory(
            "feat__q",
            "feat/q",
            {
                f"{OLD}/runs/{run}.yaml": cursor("feat/q", spec=spec(slug)),
                f"{OLD}/implemented/specs/{slug}-design.md": "s",
                f"{OLD}/implemented/journals/specs/{slug}.md": "j",
            },
            merged=SHA["a"],
        )
        .file("README.md", "r")
    )
    joined = tree.join()
    assert every_file(joined) == sorted(f.path for f in tree.files)
    assert sorted(placed(joined.features[0]).values()) == [
        "runs/q/run.yaml",
        "spec-journal.md",
        "spec.md",
    ]


def test_a_branch_with_no_run_yet_and_two_specs_is_the_one_its_rows_or_its_plan_are_for() -> None:
    """One directory, one branch: the other spec there is a feature of that branch too, named
    for its title."""
    for beside in (
        {"docs/acceptance/features/2026-12-05-b.yaml": rows("r")},
        {f"{plan('2026-12-06-p')}/_meta.yaml": meta("2026-12-05-b")},
    ):
        tree = Tree().directory(
            "feat__x", "feat/x", {spec("2026-12-01-a"): "a", spec("2026-12-05-b"): "b", **beside}
        )
        other, mine = sorted(tree.join().features, key=lambda f: f.id)
        assert (mine.id, other.id) == ("2026-12-x", "2026-12-a")
        assert mine.file.branch == other.file.branch == "feat/x"
        assert placed(mine)[spec("2026-12-05-b")] == "spec.md" and len(mine.files) == 2
        assert list(placed(other)) == [spec("2026-12-01-a")]


def test_one_spec_with_two_journals_names_the_one_that_has_no_place() -> None:
    journal = f"{FR}/journals/specs/2026-12-02-s.md"
    tree = (
        Tree()
        .directory("feat__x", "feat/x", {
            f"{FR}/runs/r.yaml": cursor("feat/x", spec=spec("2026-12-02-s")), journal: "mine"})
        .directory("moved__s", "moved/s", {spec("2026-12-02-s"): "s", journal: "older"})
    )  # fmt: skip
    with pytest.raises(JoinError, match=f"features/moved__s/{journal}.*spec journal of its own"):
        tree.join()


def test_rows_of_a_spec_nobody_has_beside_the_branchs_own_are_a_feature_of_their_own() -> None:
    """Rule 6. Of one spec with two fragments, neither may take the other's place."""
    at = "docs/acceptance/features"
    two = {
        f"{at}/2026-12-01-a.yaml": rows("r"),
        f"{at}/2026-12-02-typo.yaml": rows("s"),
    }
    tree = Tree().directory("feat__x", "feat/x", {spec("2026-12-01-a"): "a", **two})
    typo, mine = sorted(tree.join().features, key=lambda f: f.id)
    assert (mine.id, typo.id) == ("2026-12-x", "2026-12-typo")
    assert mine.file.branch == typo.file.branch == "feat/x"
    assert list(placed(typo)) == [f"{at}/2026-12-02-typo.yaml"]
    again = tree.directory("moved__a", "moved/a", {f"{at}/2026-12-01-a.yaml": rows("t")})
    with pytest.raises(JoinError, match="moved__a/.*acceptance rows of its own"):
        again.join()


def test_a_spec_journal_whose_name_is_not_its_specs_keeps_its_old_path() -> None:
    """The journal of an earlier fr has no date in its name, and its spec has."""
    slug, journal = "2026-11-02-reports", f"{FR}/journals/specs/reports.md"
    tree = Tree().directory(f"moved__{slug}", f"moved/{slug}", {spec(slug): "# R\n"})
    tree.directory("moved__reports", "moved/reports", {journal: "one"})
    feature = by_id(tree.join())["2026-11-reports"]
    assert placed(feature)[journal] == "spec-journal.md"
    assert feature.file.formerly is not None
    assert feature.file.formerly.spec == slug
    assert feature.file.formerly.paths == {journal: "spec-journal.md"}
