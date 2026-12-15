"""The clean layout reads a branch once, and answers about many features at once (spec
2026-12-12-fr-branch-layout R9, section E; plan phase 3, task 3).

The branches here are made as the conversion makes them: a chain of commits of its own (one for
each feature, then one for each thing recorded after a merge, each dated as the thing it
carries), and a last commit with the clean tree whose FIRST parent is the old tip and whose
second is the chain. A plain `git log --name-only` names no file for such a merge: git itself
is the oracle here, as in `test_refhistory`.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from fr.artifacts import clean_index, paths
from fr.artifacts.clean_layout import AmbiguousIdError, CleanLayout, clean_over
from fr.artifacts.feature_kind import FeatureFile, Formerly, render_feature
from fr.artifacts.view import ViewUnreachable
from fr.placement import refhistory
from fr.placement.merged import MergedFeature
from fr.settings import SettingsError

from tests.unit.settings_repo import git

A = "a" * 40
EPOCH = 1_750_000_000
MONTHS = ("2026-11", "2026-12")
REF = paths.MEMORY_REF
PLAN_META = "schema_version: 2\n"


@dataclass
class Spec:
    """One feature as the chain carries it."""

    month: str
    name: str
    files: dict[str, str] = field(default_factory=dict)
    links: dict[str, str] = field(default_factory=dict)
    """A path below the feature that is a link, and its target."""
    later: list[tuple[int, str, str]] = field(default_factory=list)
    """(when, path below the feature, text): written in a commit of its own after."""
    formerly: Formerly | None = None
    branch: str | None = None
    merge_at: int | None = None
    """When its merge commit was made; by default just after its own commit of the chain."""
    when: int = 0

    @property
    def id(self) -> str:
        return f"{self.month}-{self.name}"

    @property
    def rel(self) -> str:
        return f"features/{self.month}/{self.name}"


@dataclass
class Built:
    wt: Path
    specs: list[Spec]
    product: Path
    times: list[int]
    shas: list[str]

    def dir(self, i: int) -> Path:
        return self.wt / self.specs[i].rel


def _data(text: str) -> bytes:
    raw = text.encode()
    return b"data %d\n" % len(raw) + raw + b"\n"


def _file(path: str, text: str, mode: str = "100644") -> bytes:
    return f"M {mode} inline {path}\n".encode() + _data(text)


def _commit(
    ref: str,
    when: int,
    files: list[bytes],
    *,
    mark: int | None = None,
    merge: int | None = None,
    clean: bool = False,
    after: bool = False,
) -> bytes:
    out = f"commit {ref}\n".encode()
    out += f"mark :{mark}\n".encode() if mark else b""
    out += f"committer t <t@example.invalid> {when} +0000\n".encode() + _data("m")
    out += f"from {ref}^0\n".encode() if after else b""
    out += f"merge :{merge}\n".encode() if merge else b""
    out += b"deleteall\n" if clean else b""
    return out + b"".join(files) + b"\n"


def _import(repo: Path, stream: bytes) -> None:
    done = subprocess.run(
        ["git", "-C", str(repo), "fast-import", "--quiet"], input=stream, capture_output=True
    )
    assert done.returncode == 0, done.stderr.decode()


def _tree(spec: Spec) -> list[bytes]:
    own = FeatureFile(fr_schema=1, branch=spec.branch, base=A, formerly=spec.formerly)
    files = {"feature.yaml": render_feature(own), **spec.files}
    return [_file(f"{spec.rel}/{k}", v) for k, v in files.items()] + [
        _file(f"{spec.rel}/{k}", v, "120000") for k, v in spec.links.items()
    ]


def build(tmp_path: Path, specs: list[Spec], *, name: str = "wt") -> Built:
    """A branch `fr` whose tip is the conversion's merge commit, checked out at `wt`, with
    `refs/remotes/origin/fr` naming it, and a product repository with one merge for each."""
    wt = tmp_path / name
    git(tmp_path, "init", "-q", "-b", "fr", str(wt))
    stream = _commit("refs/heads/fr", EPOCH - 3000, [_file("features/feat__old/OWNER", "x\n")])
    stream += _commit("refs/heads/fr", EPOCH - 2000, [_file("README.md", "old\n")])
    mark = 0
    for i, spec in enumerate(specs):
        spec.when = EPOCH + 100 + 10 * i
        mark += 1
        stream += _commit("refs/heads/chain", spec.when, _tree(spec), mark=mark)
    last = EPOCH + 100 + 10 * len(specs)
    later = sorted((when, s.rel, rel, text) for s in specs for when, rel, text in s.later)
    for when, top, rel, text in later:
        mark += 1
        last = max(last, when)
        stream += _commit("refs/heads/chain", when, [_file(f"{top}/{rel}", text)], mark=mark)
    everything = [line for s in specs for line in _tree(s)]
    everything += [_file(f"{s.rel}/{r}", t) for s in specs for _, r, t in sorted(s.later)]
    stream += _commit("refs/heads/fr", last + 100, everything, merge=mark, clean=True)
    _import(wt, stream)
    git(wt, "reset", "-q", "--hard", "fr")
    git(wt, "update-ref", REF, "fr")
    product = tmp_path / f"{name}-product"
    git(tmp_path, "init", "-q", "-b", "main", str(product))
    times = [s.merge_at if s.merge_at is not None else s.when + 5 for s in specs]
    _import(
        product,
        b"".join(
            _commit("refs/heads/main", when, [_file("f.txt", f"{n}\n")])
            for n, when in enumerate(times)
        ),
    )
    shas = git(product, "rev-list", "--reverse", "main").split()
    return Built(wt, specs, product, times, shas)


def features(count: int) -> list[Spec]:
    out = []
    for i in range(count):
        spec = Spec(
            MONTHS[i % len(MONTHS)],
            f"f{i}",
            {
                "spec.md": f"spec {i}\n",
                "plans/p/_meta.yaml": PLAN_META,
                f"runs/f{i}/run.yaml": "x: 1\n",
                "after-merge/merged.yaml": f"- {{merged: {A}}}\n",
            },
            branch=f"feat/f{i}",
        )
        if i % 50 == 0:
            spec.formerly = Formerly(
                features=[f"feat__f{i}"], plans={"p": f"2026-01-p{i}"}, spec=f"2026-01-s{i}"
            )
        out.append(spec)
    return out


def merged(built: Built, i: int) -> MergedFeature:
    spec = built.specs[i]
    return MergedFeature(
        feature=spec.id,
        root=built.dir(i),
        branch=spec.branch,
        sha=built.shas[i],
        heads=(),
        position=i,
        cached=False,
    )


def over(built: Built, *, pushed: bool = False) -> CleanLayout:
    return clean_over(
        built.wt,
        paths.QUIET,
        product=built.product,
        month=lambda: "2026-12",
        pushed=(built.wt, REF) if pushed else None,
    )


@contextmanager
def counted(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[list[str]]]:
    """Every git process a block starts."""
    real = subprocess.run
    seen: list[list[str]] = []

    def run(argv: object, *args: object, **kwargs: object) -> object:
        if isinstance(argv, list | tuple) and argv and "git" in str(argv[0]):
            seen.append([str(a) for a in argv])
        return real(argv, *args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(subprocess, "run", run)
    yield seen


@pytest.fixture(scope="module")
def big(tmp_path_factory: pytest.TempPathFactory) -> Built:
    return build(tmp_path_factory.mktemp("big"), features(600))


@pytest.fixture(autouse=True)
def _fresh() -> None:
    clean_index.clear()
    refhistory.clear()


# --- the index is read once ---------------------------------------------------------------


def test_one_feature_by_branch_by_id_and_by_an_old_id_costs_three_processes_in_all(
    big: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    with counted(monkeypatch) as calls:
        lay = over(big, pushed=True)
        assert lay.feature_of_branch("feat/f301") == big.specs[301].id
        assert lay.path("spec", big.specs[7].id) == big.dir(7) / "spec.md"
        assert lay.path("plan", "2026-01-p100") == big.dir(100) / "plans/p"
        assert lay.path("spec", "2026-01-s150") == big.dir(150) / "spec.md"
        first = len(calls)
        assert lay.feature_of_branch("feat/f599") == big.specs[599].id
        assert lay.path("plan", f"{big.specs[8].id}--p") == big.dir(8) / "plans/p"
        assert lay.path("plan", "2026-01-p450") == big.dir(450) / "plans/p"
        assert len(lay.features()) == 600
    assert len(calls) == first, "a second lookup starts nothing"
    assert first <= 3, calls


def test_the_features_of_a_commit_are_what_its_tree_holds(big: Built) -> None:
    lay = over(big, pushed=True)
    assert [f.id for f in lay.features()] == sorted(s.id for s in big.specs)
    one = lay.index.entries[big.specs[0].id]
    assert one.file is not None and one.file.branch == "feat/f0" and one.merged
    assert one.rel == "features/2026-11/f0"


def test_a_tip_already_read_costs_only_the_question_which_commit_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = build(tmp_path, features(3))
    over(built, pushed=True).features()
    with counted(monkeypatch) as calls:
        assert len(over(built, pushed=True).features()) == 3
    assert len(calls) == 1
    other = build(tmp_path, features(4), name="other")
    git(built.wt, "fetch", "-q", str(other.wt), "fr:refs/heads/theirs")
    git(built.wt, "update-ref", REF, "theirs")
    assert len(over(built, pushed=True).features()) == 4, "a moved tip is read again"


def test_a_ref_that_names_no_commit_is_unreachable_not_empty(tmp_path: Path) -> None:
    built = build(tmp_path, features(1))
    lay = clean_over(built.wt, paths.QUIET, pushed=(built.wt, "refs/remotes/origin/nothing"))
    with pytest.raises(ViewUnreachable, match="refs/remotes/origin/nothing"):
        lay.features()


def test_the_index_of_a_commit_judges_what_whoever_pushed_wrote(tmp_path: Path) -> None:
    good = Spec("2026-12", "ok", {"spec.md": "s\n"}, branch="feat/ok")
    bad = Spec("2026-12", "bad", branch="feat/bad")
    linked = Spec("2026-12", "linked", links={"feature.yaml": "../../../x"}, branch="feat/l")
    built = build(tmp_path, [good, bad, linked])
    extra = _commit(
        "refs/heads/fr",
        EPOCH + 9000,
        [
            _file(
                "features/2026-12/bad/feature.yaml", "fr_schema: 1\nbranch: feat/x\nsurprise: 1\n"
            ),
            _file("features/2026-10", "../../elsewhere", "120000"),
            _file("features/2026-12/evil", "../../elsewhere", "120000"),
            _file("features/2026-12/a--b/feature.yaml", "fr_schema: 1\n"),
            _file("repo/formerly.yaml", "paths: {}\nsurprise: 1\n"),
        ],
        after=True,
    )
    _import(built.wt, extra)
    git(built.wt, "update-ref", REF, "refs/heads/fr")
    lay = over(built, pushed=True)
    by_id = {f.id: f.branch for f in lay.features()}
    assert by_id["2026-12-ok"] == "feat/ok" and by_id["2026-12-bad"] is None
    with pytest.raises(SettingsError, match="2026-12/bad"):  # in doubt, never "none"
        lay.feature_of_branch("feat/x")
    assert set(lay.linked_out()) == {"2026-10", "2026-12-evil"}
    problems = lay.problems()
    assert any("surprise" in p for p in problems["2026-12-bad"])
    assert any("link" in p for p in problems["2026-12-linked"])
    assert "features/2026-12/a--b" in problems
    assert any("surprise" in p for p in problems["repo"])


def test_an_old_id_that_two_features_hold_is_refused_naming_both(tmp_path: Path) -> None:
    one = Spec("2026-12", "one", branch="feat/1", formerly=Formerly(plans={"p": "2026-01-same"}))
    two = Spec("2026-12", "two", branch="feat/2", formerly=Formerly(plans={"q": "2026-01-same"}))
    lay = over(build(tmp_path, [one, two]), pushed=True)
    with pytest.raises(AmbiguousIdError) as raised:
        lay.path("plan", "2026-01-same")
    assert "2026-12-one" in str(raised.value) and "2026-12-two" in str(raised.value)


def test_the_files_below_a_feature_come_from_the_listing_and_no_link_is_among_them(
    tmp_path: Path,
) -> None:
    spec = Spec("2026-12", "x", {"spec.md": "s\n"}, links={"evidence/leak": "/x"}, branch="feat/x")
    lay = over(build(tmp_path, [spec]), pushed=True)
    (entry,) = lay.index.entries.values()
    assert list(lay.index.files_of(entry)) == ["feature.yaml", "spec.md"]


# --- frozen commits, from one read of the history ------------------------------------------


def _oracle(built: Built, i: int) -> str | None:
    out = git(
        built.wt, "log", "-1", f"--before={built.times[i]}", "--format=%H", REF, "--",
        built.specs[i].rel,
    ).strip()  # fmt: skip
    return out or None


def test_a_frozen_commit_of_each_feature_is_gits_own_on_a_converted_branch(
    big: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay = over(big)
    asked = [merged(big, i) for i in range(len(big.specs))]
    with counted(monkeypatch) as calls:
        got = lay.frozen_commits(asked, "spec")
    assert len(calls) <= 12, "the processes do not grow with the features"
    for i, spec in enumerate(big.specs):
        sha, why = got[spec.id]
        assert sha is not None and sha == _oracle(big, i), spec.id
        assert why is None
    assert lay.frozen_commit(asked[5], "spec") == got[big.specs[5].id]


def test_the_frozen_commits_cost_the_same_few_processes_for_few_features_and_many(
    tmp_path: Path, big: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    counts = []
    for built in (build(tmp_path, features(20)), big):
        refhistory.clear()
        with counted(monkeypatch) as calls:
            over(built).frozen_commits([merged(built, i) for i in range(len(built.specs))], "spec")
        counts.append(len(calls))
    assert counts[0] == counts[1], counts


def test_a_later_record_is_not_the_frozen_commit(tmp_path: Path) -> None:
    """A thing recorded after a merge has a commit of its own, dated when it was recorded: the
    frozen commit is the last one at or before the merge, as git says."""
    late = Spec("2026-12", "x", {"spec.md": "s\n"}, branch="feat/x")
    late.later = [(EPOCH + 5000, "after-merge/spec-journal.md", "late\n")]
    late.merge_at = EPOCH + 6000
    early = Spec("2026-12", "y", {"spec.md": "s\n"}, branch="feat/y", merge_at=EPOCH + 100)
    built = build(tmp_path, [late, early])
    got = over(built).frozen_commits([merged(built, 0), merged(built, 1)], "spec")
    sha, why = got[late.id]
    assert sha == _oracle(built, 0) and sha is not None and why is None

    assert got[early.id][0] is None and got[early.id][1] is not None
    assert _oracle(built, 1) is None


def test_a_branch_that_is_gone_gives_every_feature_its_own_reason(tmp_path: Path) -> None:
    built = build(tmp_path, features(2))
    git(built.wt, "update-ref", "-d", REF)
    lay = over(built)
    got = lay.frozen_commits([merged(built, 0), merged(built, 1)], "spec")
    assert all(sha is None and why for sha, why in got.values())
    assert lay.frozen_commit(merged(built, 0), "spec") == got[built.specs[0].id]


def test_a_layout_with_no_product_cannot_read_the_history(tmp_path: Path) -> None:
    built = build(tmp_path, features(1))
    lay = clean_over(built.wt, paths.QUIET)
    with pytest.raises(Exception, match="product"):
        lay.frozen_commits([merged(built, 0)], "spec")


# --- a checkout read again ----------------------------------------------------------------------


def test_a_checkout_read_again_opens_only_the_files_that_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts import clean_index

    directories = [tmp_path / "features/2026-12" / name for name in ("a", "b")]
    for d in directories:
        (d / "after-merge").mkdir(parents=True)
        (d / "feature.yaml").write_text(f"fr_schema: 1\nbranch: feat/{d.name}\n")
    monkeypatch.setattr(clean_index, "_SETTLED_NS", 0)
    opened: list[str] = []
    real = clean_index.read_text_checked

    def watched(base: Path, path: Path, *rest: int) -> tuple[str | None, str | None]:
        opened.append(Path(path).relative_to(tmp_path).as_posix())
        return real(base, path, *rest)

    monkeypatch.setattr(clean_index, "read_text_checked", watched)

    def read() -> tuple[clean_index.Index, list[str]]:
        opened.clear()
        index = clean_index.read_disk(tmp_path)
        return index, [o for o in opened if o.startswith("features/")]

    first = read()
    assert len(first[1]) == 2
    again = read()
    assert again[1] == [] and again[0].entries == first[0].entries
    (directories[0] / "feature.yaml").write_text("fr_schema: 1\nbranch: feat/c\n")  # same size
    index, asked = read()
    assert asked == ["features/2026-12/a/feature.yaml"]
    assert index.entries["2026-12-a"].claims[0] == "feat/c"
    (directories[1] / "after-merge/merged.yaml").write_text("[]\n")
    assert read()[0].entries["2026-12-b"].merged


def test_a_file_that_was_just_written_is_read_every_time(tmp_path: Path) -> None:
    from fr.artifacts import clean_index

    (d := tmp_path / "features/2026-12/a").mkdir(parents=True)
    (d / "feature.yaml").write_text("fr_schema: 1\nbranch: feat/a\n")
    clean_index.read_disk(tmp_path)
    assert str(d) not in clean_index._READ
