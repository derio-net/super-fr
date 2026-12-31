"""Architecture: what Other holds, and definition changes apart from growth (spec
2026-12-batch-origins-freshness R8-R15, R17).

The figures are worked out BY HAND below, never by the code under test. The fixture repo is
a real throwaway git repo under tmp_path; the repo under test is never read or written.
Fictional owner and repo (`example-org/widgets`).

Fixture repo, by hand (a line is one `\\n`-terminated row):

    tag `then`   core/a.py 3   cli/main.py 5   README.md 2   docs/guide.md 4
    HEAD         core/a.py 6   core/b.py 2     cli/main.py 5   README.md 2   docs/guide.md 4
                 shared/both.py 7   deep/a/b/c/d/e/f.txt 3          7 files, 29 lines

    core  (core/**, shared/**)   then 1 file / 3 lines     now 3 files / 15 lines
    cli   (cli/*.py, shared/*)   then 1 file / 5 lines     now 2 files / 12 lines
    Other (no glob)              then 2 files / 6 lines    now 3 files /  9 lines
      at HEAD by directory: docs 4 lines, deep/a/b/c/d 3 (six levels cut to five),
      (repo root) 2
    covered at HEAD: core/a, core/b, shared/both (in both, counted once), cli/main
      = 6 + 2 + 7 + 5 = 20 of 29 lines = 69%
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import triage_architecture_cmd, triage_cmd
from fr.triage.architecture import (
    Subsystems,
    measure,
    render_architecture,
)
from fr.triage.definitions import (
    DEFINITIONS_DIR,
    Counted,
    Moved,
    canonical,
    load_record,
    write_entry,
)
from fr.triage.errors import TriageError
from fr.triage.fragments import Entry, Resolved
from fr.triage.gitseam import Checkout, GitError
from typer.testing import CliRunner

from tests.unit.triage_board_fixtures import busy, facts, issue, j, judgements

pytestmark = pytest.mark.own_artifacts

SCOPE = "example-org/widgets"
DASH = "—"
AT = datetime(2026, 12, 31, 8, 41, tzinfo=UTC)

SUBSYSTEMS: dict[str, Any] = {
    "subsystems": [
        {"name": "core", "path": ["core/**", "shared/**"], "then_ref": "then",
         "themes": ["engine"]},
        {"name": "cli", "path": ["cli/*.py", "shared/*"], "then_ref": "then", "themes": ["cli"]},
    ]
}  # fmt: skip


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _write(root: Path, files: dict[str, int]) -> None:
    for name, lines in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("".join(f"row {n}\n" for n in range(lines)), encoding="utf-8")


def _commit(repo: Path, files: dict[str, int], message: str) -> None:
    _write(repo, files)
    _git(repo, "add", ".")
    _git(repo, "commit", "--quiet", "-m", message)


def _init(repo: Path) -> None:
    repo.mkdir()
    _git(repo, "init", "--quiet", "--initial-branch=main")
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(repo, "config", k, v)


@pytest.fixture
def checkout(tmp_path: Path) -> Checkout:
    repo = tmp_path / "repo"
    _init(repo)
    _commit(repo, {"core/a.py": 3, "cli/main.py": 5, "README.md": 2, "docs/guide.md": 4}, "then")
    _git(repo, "tag", "then")
    _commit(
        repo, {"core/a.py": 6, "core/b.py": 2, "shared/both.py": 7, "deep/a/b/c/d/e/f.txt": 3},
        "now",
    )  # fmt: skip
    return Checkout(repo)


def _subs(raw: dict[str, Any] = SUBSYSTEMS) -> Subsystems:
    return Subsystems.model_validate(raw)


def _page(**kw: Any) -> str:
    f, jd = kw.pop("data", None) or busy()
    return render_architecture(
        f, jd,
        subsystems=kw.pop("subsystems", _subs()),
        measurement=kw.pop("measurement", None),
        resolved=kw.pop("resolved", Resolved(order=[Entry(g) for g in (
            "summary", "subsystems", "size-table", "definition-changes")])),
    )  # fmt: skip


def _between(page: str, start: str, end: str | None = None) -> str:
    a = page.index(start)
    return page[a : page.index(end, a) if end else len(page)]


def _other(page: str) -> str:
    found = re.search(r'<article class="subsystem other".*?</article>', page, re.S)
    assert found, "no Other card"
    return found.group(0)


# ------------------------------------------------------------------ the measurement


def test_a_second_measurement_of_head_after_a_commit_counts_the_new_commit(
    checkout: Checkout,
) -> None:
    """R15: the cache is keyed by commit, not by the ref's name."""
    first = measure(checkout, _subs(), now_ref="HEAD", at=AT)
    assert first.total is not None and first.total.lines == 29
    _commit(checkout.path, {"core/a.py": 1, "extra.py": 4}, "later")
    second = measure(checkout, _subs(), now_ref="HEAD", at=AT)
    assert second.total is not None and second.total.lines == 28  # 29 - 5 + 4
    assert second.total.commit != first.total.commit


def test_the_measurement_holds_each_subsystem_the_residual_and_the_totals(
    checkout: Checkout,
) -> None:
    m = measure(checkout, _subs(), now_ref="HEAD", at=AT)
    assert m.taken_at == AT and m.definitions == canonical(_subs().subsystems)
    core, cli = m.subsystems["core"], m.subsystems["cli"]
    assert (core.then and (core.then.files, core.then.lines)) == (1, 3)
    assert (core.now and (core.now.files, core.now.lines)) == (3, 15)
    assert (cli.now and (cli.now.files, cli.now.lines)) == (2, 12)
    rest = m.residual
    assert rest.then is not None and (rest.then.files, rest.then.lines) == (2, 6)
    assert rest.now is not None and (rest.now.files, rest.now.lines) == (3, 9)
    assert [(f.path, f.files, f.lines) for f in rest.folders] == [
        ("docs", 1, 4), ("deep/a/b/c/d", 1, 3), ("(repo root)", 1, 2),
    ]  # fmt: skip
    assert m.total is not None and (m.total.files, m.total.lines) == (7, 29)


def test_two_then_refs_leave_others_then_a_dash(checkout: Checkout) -> None:
    raw = {"subsystems": [SUBSYSTEMS["subsystems"][0], {**SUBSYSTEMS["subsystems"][1],
                                                         "then_ref": "HEAD"}]}  # fmt: skip
    m = measure(checkout, _subs(raw), now_ref="HEAD", at=AT)
    assert m.residual.then is None and m.residual.now is not None
    page = _page(subsystems=_subs(raw), measurement=m)
    row = re.search(r'<tr data-subsystem="Other">(.*?)</tr>', page, re.S)
    assert row
    cells = re.findall(r"<td[^>]*>(.*?)</td>", row.group(1), re.S)
    assert cells[:6] == ["Other", DASH, "3", DASH, "9", DASH]


def test_an_unresolvable_shared_then_ref_leaves_others_then_a_dash(checkout: Checkout) -> None:
    raw = {"subsystems": [{**s, "then_ref": "no-such-ref"} for s in SUBSYSTEMS["subsystems"]]}
    m = measure(checkout, _subs(raw), now_ref="HEAD", at=AT)
    assert m.residual.then is None and m.residual.now is not None
    row = re.search(r'<tr data-subsystem="Other">(.*?)</tr>',
                    _page(subsystems=_subs(raw), measurement=m), re.S)  # fmt: skip
    assert row
    cells = re.findall(r"<td[^>]*>(.*?)</td>", row.group(1), re.S)
    assert cells[:6] == ["Other", DASH, "3", DASH, "9", DASH]


def test_each_ref_is_resolved_once(checkout: Checkout, monkeypatch: pytest.MonkeyPatch) -> None:
    import fr.triage.gitseam as seam

    calls: list[list[str]] = []
    real = subprocess.run

    def spy(argv: list[str], *a: Any, **k: Any) -> Any:
        calls.append(list(argv))
        return real(argv, *a, **k)

    monkeypatch.setattr(seam.subprocess, "run", spy)
    measure(checkout, _subs(), now_ref="HEAD", at=AT)
    resolves = [c for c in calls if "rev-parse" in c]
    assert len(resolves) == 2, resolves  # `then` and `HEAD`, once each
    assert len(calls) == 6, calls  # and two processes per commit


# ------------------------------------------------------------------------ Other


def _issues_page() -> str:
    f = facts([issue(n) for n in range(1, 9)] + [issue(9, state="closed")])
    jd = judgements({
        "widgets#1": j(theme="engine"),  # placed in core
        "widgets#2": j(theme="docs"), "widgets#3": j(theme="docs"),
        "widgets#4": j(theme="ops"), "widgets#5": j(theme="build"),
        "widgets#6": j(theme=""),  # judged, with no theme
        "widgets#7": j(theme="Not Judged"),  # slugs as the `not judged` group does
    })  # fmt: skip
    return _page(data=(f, jd))


def test_other_issues_group_by_theme_most_first_ties_by_name_none_dropped() -> None:
    card = _other(_issues_page())
    groups = re.findall(r'<details class="theme" id="([^"]+)" data-theme="([^"]+)"', card)
    counts = re.findall(r'<summary>[^<]*<span class="count">(\d+)</span>', card)
    assert [label for _, label in groups] == [
        "docs", "Not Judged", "build", "no theme", "not judged", "ops",
    ]  # fmt: skip
    assert counts == ["2", "1", "1", "1", "1", "1"]
    ids = [i for i, _ in groups]
    assert ids == [
        "other-theme-docs", "other-theme-not-judged", "other-theme-build",
        "other-theme-no-theme", "other-theme-not-judged-2", "other-theme-ops",
    ]  # fmt: skip
    keys = re.findall(r'data-issue="([^"]+)"', card)
    assert sorted(keys) == sorted(f"widgets#{n}" for n in range(2, 9))  # #1 is in core
    assert 'data-theme="not judged"' in card and "widgets#8" in _between(
        card, 'data-theme="not judged"', "</details>"
    )


def test_the_other_card_spans_the_grid_and_says_files_not_measured_without_a_measurement(
) -> None:  # fmt: skip
    from fr.triage.architecture import CSS

    card = _other(_issues_page())
    assert "files not measured" in card
    assert "article.subsystem.other { grid-column: 1 / -1; }" in CSS
    page = _page()
    summary = _between(page, 'id="summary"', 'id="subsystems"')
    assert f'data-figure="in a subsystem"><b>{DASH}</b>' in summary
    row = re.search(r'<tr data-subsystem="Other">(.*?)</tr>', page, re.S)
    assert row and "%" not in row.group(0) and "%" not in summary
    assert "0%" not in card and "100%" not in card


def test_unmatched_files_group_by_directory_with_coverage_and_the_other_row(
    checkout: Checkout,
) -> None:
    m = measure(checkout, _subs(), now_ref="HEAD", at=AT)
    page = _page(measurement=m)
    card = _other(page)
    dirs = re.findall(r'<li data-dir="([^"]+)"><code>[^<]*</code><span class="v">([^<]*)</span>',
                      card)  # fmt: skip
    assert dirs == [
        ("docs", "1 file · 4 lines"),
        ("deep/a/b/c/d", "1 file · 3 lines"),
        ("(repo root)", "1 file · 2 lines"),
    ]
    assert "Show all" not in card
    summary = _between(page, 'id="summary"', 'id="subsystems"')
    assert 'data-figure="in a subsystem"><b>69%</b>' in summary
    row = re.search(r'<tr data-subsystem="Other">(.*?)</tr>', page, re.S)
    assert row
    cells = re.findall(r"<td[^>]*>(.*?)</td>", row.group(1), re.S)
    assert cells[:6] == ["Other", "2", "3", "6", "9", "+3"]
    # the existing figures keep their meaning: core and cli each count shared/both.py
    assert 'data-figure="lines now"><b>27</b>' in summary


def test_eleven_directories_show_ten_and_keep_one_behind_show_all(tmp_path: Path) -> None:
    repo = tmp_path / "eleven"
    _init(repo)
    _commit(repo, {f"d{n:02d}/f.txt": 20 - n for n in range(11)} | {"core/a.py": 1}, "c")
    raw = {"subsystems": [{"name": "core", "path": ["core/**"], "then_ref": "HEAD"}]}
    page = _page(subsystems=_subs(raw), measurement=measure(
        Checkout(repo), _subs(raw), now_ref="HEAD", at=AT))  # fmt: skip
    card = _other(page)
    shown, rest = card.split('<details id="other-dirs-all"', 1)
    assert len(re.findall(r"<li data-dir=", shown)) == 10
    assert "<summary>Show all 11</summary>" in rest
    assert re.findall(r'<li data-dir="([^"]+)"', rest) == ["d10"]  # the fewest lines


def test_only_a_measurement_that_found_nothing_with_no_other_issue_leaves_the_card_out(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "all"
    _init(repo)
    _commit(repo, {"core/a.py": 2}, "c")
    raw = {"subsystems": [{"name": "core", "path": ["**"], "then_ref": "HEAD",
                           "themes": ["core"]}]}  # fmt: skip
    m = measure(Checkout(repo), _subs(raw), now_ref="HEAD", at=AT)
    placed = (facts([issue(1)]), judgements({"widgets#1": j(theme="core")}))
    other = (facts([issue(1)]), judgements({"widgets#1": j(theme="stray")}))
    assert 'class="subsystem other"' not in _page(data=placed, subsystems=_subs(raw),
                                                  measurement=m)  # fmt: skip
    assert 'class="subsystem other"' in _page(data=placed, subsystems=_subs(raw))  # unmeasured
    card = _other(_page(data=other, subsystems=_subs(raw), measurement=m))
    assert "is in a subsystem" in card and "100%" in _page(data=placed, subsystems=_subs(raw),
                                                          measurement=m)  # fmt: skip


# ------------------------------------------------------------- the definition record


def _state(tmp_path: Path, raw: dict[str, Any] | None = SUBSYSTEMS) -> Path:
    state = tmp_path / "state"
    state.mkdir()
    f, jd = busy()
    (state / "facts.json").write_text(json.dumps(f.to_json()), encoding="utf-8")
    (state / "judgements.yaml").write_text(
        yaml.safe_dump(jd.model_dump(mode="json", by_alias=True, exclude_none=True)),
        encoding="utf-8",
    )
    if raw is not None:
        _define(state, raw)
    return state


def _define(state: Path, raw: dict[str, Any]) -> None:
    (state / "subsystems.yaml").write_text(yaml.safe_dump(raw, sort_keys=False), "utf-8")


def _render(state: Path, at: datetime, checkout: Checkout | Path) -> str:
    written = triage_architecture_cmd.write_architecture(
        triage_cmd._scope(SCOPE, None), state, now=at, warn=lambda m: None, checkout=checkout
    )
    return written.path.read_text(encoding="utf-8")


def _entries(state: Path) -> list[Path]:
    return sorted((state / DEFINITIONS_DIR).glob("*.json"))


def _source(page: str, name: str) -> str:
    line = re.search(r'<p class="sources">(.*?)</p>', page)
    assert line
    found = re.search(rf'<span class="source">{name} (.*?)</span>', line.group(1))
    assert found, name
    return found.group(1)


WIDER = {"subsystems": [{**SUBSYSTEMS["subsystems"][0],
                         "path": ["core/**", "shared/**", "docs/**"]},
                        SUBSYSTEMS["subsystems"][1]]}  # fmt: skip


def test_the_first_render_writes_one_entry_with_the_definitions_alone(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    page = _render(state, AT, checkout.path)
    [entry] = _entries(state)
    assert entry.name == "000001.json"
    body = json.loads(entry.read_text("utf-8"))
    assert body == {
        "schema": 1,
        "recorded_at": "2026-12-31T08:41:00Z",
        "definitions": [
            {"name": "cli", "path": ["cli/*.py", "shared/*"], "then_ref": "then",
             "themes": ["cli"]},
            {"name": "core", "path": ["core/**", "shared/**"], "then_ref": "then",
             "themes": ["engine"]},
        ],
    }  # fmt: skip
    assert _source(page, "definitions").startswith('<time datetime="2026-12-31T08:41:00Z">')
    section = _between(page, 'id="definition-changes"', "</section>")
    assert "Changes are recorded since 2026-12-31 08:41 UTC; earlier changes are not known" in (
        section
    )
    assert "No change since then: 2 subsystems as first recorded." in section
    assert "measured" not in section  # the first entry holds no measurement


def test_reordered_commented_or_reformatted_definitions_write_nothing(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    core, cli = SUBSYSTEMS["subsystems"]
    (state / "subsystems.yaml").write_text(
        "# the same definitions, another way\nsubsystems:\n"
        f"  - {json.dumps({**cli, 'path': ['shared/*', 'cli/*.py', 'cli/*.py']})}\n"
        f"  - {json.dumps(core)}  # core\n",
        encoding="utf-8",
    )
    _render(state, AT + timedelta(hours=1), checkout.path)
    assert len(_entries(state)) == 1


def test_an_order_that_moves_a_shared_theme_writes_one(tmp_path: Path, checkout: Checkout) -> None:
    both = [{**s, "themes": [*s["themes"], "shared"]} for s in SUBSYSTEMS["subsystems"]]
    state = _state(tmp_path, {"subsystems": both})
    _render(state, AT, checkout.path)
    _define(state, {"subsystems": list(reversed(both))})
    page = _render(state, AT + timedelta(hours=1), checkout.path)
    assert len(_entries(state)) == 2
    change = _between(page, 'class="change"', "</article>")
    assert "<b>cli</b>: themes + shared" in change and "<b>core</b>: themes − shared" in change


def test_a_glob_change_records_what_it_moved_at_the_named_commit(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)
    later = AT + timedelta(hours=1)
    page = _render(state, later, checkout.path)
    first, second = _entries(state)
    head = _git(checkout.path, "rev-parse", "--short", "HEAD")
    effect = json.loads(second.read_text("utf-8"))["effect"]
    assert effect.pop("previous") == json.loads(first.read_text("utf-8"))["definitions"]
    assert effect == {
        "ref": "HEAD",
        "commit": head,
        "rows": [
            {"name": "cli", "before": {"files": 2, "lines": 12},
             "after": {"files": 2, "lines": 12}},
            {"name": "core", "before": {"files": 3, "lines": 15},
             "after": {"files": 4, "lines": 19}},
            {"name": "Other", "before": {"files": 3, "lines": 9},
             "after": {"files": 2, "lines": 5}},
        ],
    }  # fmt: skip
    section = _between(page, 'id="definition-changes"', "</section>")
    assert f"<code>HEAD@{head}</code>" in section
    assert "<b>core</b>: globs + docs/**" in section
    core = re.search(r'<tr data-name="core">(.*?)</tr>', section, re.S)
    assert core and re.findall(r"<td[^>]*>(.*?)</td>", core.group(1)) == [
        "core", "3 → 4", "15 → 19", "+4",
    ]  # fmt: skip
    other = re.search(r'<tr data-name="Other">(.*?)</tr>', section, re.S)
    assert other and other.group(1).endswith('<td class="n">-4</td>')
    assert _source(page, "definitions").startswith('<time datetime="2026-12-31T09:41:00Z">')
    assert first.name < second.name


def _moved(section: str, name: str) -> list[str]:
    row = re.search(rf'<tr data-name="{name}">(.*?)</tr>', section, re.S)
    assert row, name
    return re.findall(r"<td[^>]*>(.*?)</td>", row.group(1))


def test_an_added_subsystem_and_a_changed_baseline_ref_are_named(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    docs = {"name": "docs", "path": ["docs/**"], "then_ref": "then"}
    _define(state, {"subsystems": [*SUBSYSTEMS["subsystems"], docs]})
    page = _render(state, AT + timedelta(hours=1), checkout.path)
    section = _between(page, 'id="definition-changes"', "</section>")
    assert "added <b>docs</b>" in section
    assert _moved(section, "docs") == ["docs", f"{DASH} → 1", f"{DASH} → 4", "+4"]
    assert _moved(section, "Other")[-1] == "-4"
    core, cli = SUBSYSTEMS["subsystems"]
    _define(state, {"subsystems": [{**core, "then_ref": "HEAD"}, cli, docs]})
    page = _render(state, AT + timedelta(hours=2), checkout.path)
    newest = _between(page, 'data-entry="000003.json"', "</article>")
    assert "<b>core</b>: baseline ref then → HEAD" in newest
    assert {_moved(newest, n)[-1] for n in ("core", "cli", "docs", "Other")} == {"+0"}


def test_the_now_ref_is_what_is_measured_and_recorded(tmp_path: Path, checkout: Checkout) -> None:
    state = _state(tmp_path)
    argv = ["triage", "architecture", "render", "--repo", SCOPE, "--dir", str(state),
            "--checkout", str(checkout.path), "--now-ref", "then"]  # fmt: skip
    assert CliRunner().invoke(app, argv).exit_code == 0
    _define(state, WIDER)
    assert CliRunner().invoke(app, argv).exit_code == 0
    effect = json.loads(_entries(state)[1].read_text("utf-8"))["effect"]
    assert effect["ref"] == "then"
    assert effect["commit"] == _git(checkout.path, "rev-parse", "--short", "then")
    core = next(r for r in effect["rows"] if r["name"] == "core")
    assert core == {"name": "core", "before": {"files": 1, "lines": 3},
                    "after": {"files": 2, "lines": 7}}  # fmt: skip
    page = (state / "architecture.html").read_text("utf-8")
    row = re.search(r'<tr data-subsystem="core">(.*?)</tr>', page, re.S)
    assert row and re.findall(r"<td[^>]*>(.*?)</td>", row.group(1), re.S)[4] == "7"


def test_a_ref_git_cannot_count_is_named_in_the_notes(tmp_path: Path, checkout: Checkout) -> None:
    state = _state(tmp_path)
    warned: list[str] = []
    written = triage_architecture_cmd.write_architecture(
        triage_cmd._scope(SCOPE, None), state, now=AT, warn=warned.append,
        checkout=checkout.path, now_ref="no-such-ref",
    )  # fmt: skip
    why = f"not measured: no-such-ref names no commit in {checkout.path}"
    assert why in warned and why in written.path.read_text("utf-8")


def test_more_commits_leave_an_entry_and_its_figures_as_recorded(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)
    _render(state, AT + timedelta(hours=1), checkout.path)
    recorded = {p.name: p.read_bytes() for p in _entries(state)}
    _commit(checkout.path, {"docs/more.md": 10}, "growth")
    page = _render(state, AT + timedelta(hours=2), checkout.path)
    assert {p.name: p.read_bytes() for p in _entries(state)} == recorded
    section = _between(page, 'id="definition-changes"', "</section>")
    core = re.search(r'<tr data-name="core">(.*?)</tr>', section, re.S)
    assert core and '<td class="n">15 → 19</td>' in core.group(1)  # not today's 29
    table = _between(page, 'id="size-table"', "</section>")
    assert "Change compares two commits under one set of definitions" in table
    row = re.search(r'<tr data-subsystem="core">(.*?)</tr>', table, re.S)
    assert row and '<td class="n">29</td>' in row.group(1)  # today's growth is in Size


def test_an_unmeasurable_change_writes_nothing_until_a_render_can_measure_it(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)
    page = _render(state, AT + timedelta(hours=1), tmp_path / "no-clone")
    assert len(_entries(state)) == 1
    assert _source(page, "definitions") == "not recorded yet"
    assert _source(page, "code measured") == "never"
    assert "the effect is not measured yet" in page and "No change since then" not in page
    page = _render(state, AT + timedelta(hours=2), checkout.path)
    assert len(_entries(state)) == 2 and "the effect is not measured yet" not in page


@pytest.mark.parametrize(
    ("name", "content", "says"),
    [
        ("000002.json", b"{not json", "Invalid JSON"),
        ("000002.json", b"\xff\xfe", "utf-8"),
        ("000002.json", b'{"schema": 2, "recorded_at": "2026-12-31T09:00:00Z", "definitions": []}',
         "schema: Input should be 1"),
        ("copy.json", None, "its name is not an entry&#x27;s number"),
    ],
    ids=["not-json", "not-utf8", "a-newer-schema", "a-valid-entry-misnamed"],
)  # fmt: skip
def test_an_unreadable_entry_is_named_nothing_is_written_and_the_page_renders(
    tmp_path: Path, checkout: Checkout, name: str, content: bytes | None, says: str
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    bad = state / DEFINITIONS_DIR / name
    bad.write_bytes(_entries(state)[0].read_bytes() if content is None else content)
    before = {p.name: p.read_bytes() for p in _entries(state)}
    _define(state, WIDER)
    page = _render(state, AT + timedelta(hours=1), checkout.path)
    assert {p.name: p.read_bytes() for p in _entries(state)} == before
    assert _source(page, "definitions") == "unreadable"
    assert f'data-unreadable="definitions/{name}"' in page and says in page
    assert "The oldest entry that can be read is from 2026-12-31 08:41 UTC." in page
    assert "Changes are recorded since" not in page
    notes = _between(page, '<ul class="notes">', "</ul>")
    assert f"definitions/{name} cannot be read" in notes


def test_a_record_that_cannot_be_listed_or_written_is_said_and_the_page_renders(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    (state / DEFINITIONS_DIR).write_text("a file where the directory goes", encoding="utf-8")
    page = _render(state, AT, checkout.path)
    assert _source(page, "definitions") == "unreadable"
    assert 'data-unreadable="definitions"' in page
    assert (state / DEFINITIONS_DIR).is_file()


def test_an_entry_that_cannot_be_written_costs_the_entry_not_the_page(
    tmp_path: Path, checkout: Checkout, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)

    def full(*_: Any, **__: Any) -> None:
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as broken:
        broken.setattr("fr.triage.definitions.os.link", full)
        page = _render(state, AT + timedelta(hours=1), checkout.path)
    assert "definitions are not recorded: [Errno 28] No space left on device" in page
    assert "the change could not be written yet" in page
    assert "the effect is not measured yet" not in page
    assert [p.name for p in (state / DEFINITIONS_DIR).iterdir()] == ["000001.json"]


def test_a_taken_number_is_not_replaced(tmp_path: Path) -> None:
    """Two renders saw the same (empty) record: the second finds the number taken."""
    defs, other = canonical(_subs().subsystems), canonical(_subs(WIDER).subsystems)
    seen = load_record(tmp_path)
    write_entry(tmp_path, seen, defs, at=AT, effect=None)
    [first] = _entries(tmp_path)
    before = first.read_bytes()
    write_entry(tmp_path, seen, other, at=AT + timedelta(seconds=1), effect=None)
    assert [p.name for p in _entries(tmp_path)] == ["000001.json"]
    assert first.read_bytes() == before
    assert [p.name for p in (tmp_path / DEFINITIONS_DIR).iterdir()] == ["000001.json"]


@pytest.mark.parametrize(
    ("subsystems", "says"),
    [
        ([{"name": "a", "path": ["a/**"], "then_ref": "HEAD"},
          {"name": "a", "path": ["b/**"], "then_ref": "HEAD"}], "two subsystems are named a"),
        ([{"name": "Other", "path": ["a/**"], "then_ref": "HEAD"}], "named Other"),
    ],
)  # fmt: skip
def test_a_duplicate_name_or_other_is_refused_by_file_name(
    tmp_path: Path, subsystems: list[dict[str, Any]], says: str
) -> None:
    state = _state(tmp_path, {"subsystems": subsystems})
    result = CliRunner().invoke(
        app, ["triage", "architecture", "render", "--repo", SCOPE, "--dir", str(state)]
    )
    assert result.exit_code == 2
    assert "subsystems.yaml" in result.output and says in result.output
    with pytest.raises(TriageError, match=re.escape(str(state / "subsystems.yaml"))):
        triage_architecture_cmd.load_subsystems(state / "subsystems.yaml")
    assert not (state / DEFINITIONS_DIR).exists()


def test_no_subsystems_yaml_writes_no_record(tmp_path: Path, checkout: Checkout) -> None:
    state = _state(tmp_path, None)
    page = _render(state, AT, checkout.path)
    assert not (state / DEFINITIONS_DIR).exists()
    assert _source(page, "definitions") == "none"
    assert "No subsystems.yaml, so there are no definitions now." in page


def test_a_deleted_subsystems_yaml_hides_no_entry(tmp_path: Path, checkout: Checkout) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)
    _render(state, AT + timedelta(hours=1), checkout.path)
    (state / "subsystems.yaml").unlink()
    page = _render(state, AT + timedelta(hours=2), checkout.path)
    section = _between(page, 'id="definition-changes"', "</section>")
    assert "there are no definitions now" in section and "globs + docs/**" in section
    assert _source(page, "definitions") == "none" and len(_entries(state)) == 2


def test_emptied_definitions_are_a_change_like_any_other(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, {"subsystems": []})
    page = _render(state, AT + timedelta(hours=1), checkout.path)
    section = _between(page, 'id="definition-changes"', "</section>")
    assert "removed <b>cli</b>" in section and "removed <b>core</b>" in section
    other = re.search(r'<tr data-name="Other">(.*?)</tr>', section, re.S)
    assert other and '<td class="n">9 → 29</td>' in other.group(1)


def test_a_clock_behind_the_newest_entry_still_records_one_entry_after_it(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)
    for minutes in (10, 9, 8):  # every clock here is behind the first entry's
        page = _render(state, AT - timedelta(minutes=minutes), checkout.path)
    assert [p.name for p in _entries(state)] == ["000001.json", "000002.json"]
    assert "globs + docs/**" in page and "globs − docs/**" not in page
    assert _source(page, "definitions").startswith('<time datetime="2026-12-31T08:31:00Z">')


def test_an_empty_glob_and_theme_are_read_back(tmp_path: Path, checkout: Checkout) -> None:
    core = {**SUBSYSTEMS["subsystems"][0], "path": ["core/**", ""], "themes": [""]}
    state = _state(tmp_path, {"subsystems": [core]})
    _render(state, AT, checkout.path)
    record = load_record(state)
    assert record.unreadable == () and record.latest is not None
    assert record.latest.definitions[0].path == ("", "core/**")


def test_a_lost_middle_entry_changes_no_other_entrys_change(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)
    _render(state, AT + timedelta(hours=1), checkout.path)
    wider_cli = {**SUBSYSTEMS["subsystems"][1], "path": ["cli/*.py", "shared/*", "deep/**"]}
    _define(state, {"subsystems": [WIDER["subsystems"][0], wider_cli]})
    _render(state, AT + timedelta(hours=2), checkout.path)
    _, middle, _ = _entries(state)
    middle.write_text("{not json", encoding="utf-8")
    for lost in (False, True):
        if lost:
            middle.unlink()
        page = _render(state, AT + timedelta(hours=3), checkout.path)
        section = _between(page, 'id="definition-changes"', "</section>")
        assert "globs + deep/**" in section and "docs/**" not in section
        assert ("so what it changed is not known" in section) is not lost


def test_a_change_back_is_kept_when_the_entry_before_it_is_lost(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    for hours, raw in enumerate((SUBSYSTEMS, WIDER, SUBSYSTEMS)):
        _define(state, raw)
        _render(state, AT + timedelta(hours=hours), checkout.path)
    _entries(state)[1].unlink()
    page = _render(state, AT + timedelta(hours=3), checkout.path)
    assert "globs − docs/**" in page and "No change since then" not in page
    assert _source(page, "definitions").startswith('<time datetime="2026-12-31T10:41:00Z">')


def test_a_change_made_again_is_kept_when_the_entry_between_is_lost(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    for hours, raw in enumerate((SUBSYSTEMS, WIDER, SUBSYSTEMS, WIDER)):
        _define(state, raw)
        _render(state, AT + timedelta(hours=hours), checkout.path)
    _entries(state)[2].unlink()
    page = _render(state, AT + timedelta(hours=4), checkout.path)
    assert page.count('<article class="change"') == 2
    assert _source(page, "definitions").startswith('<time datetime="2026-12-31T11:41:00Z">')


def test_an_unreadable_newest_entry_never_reads_as_no_change(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    (state / DEFINITIONS_DIR / "000002.json").write_text("{", encoding="utf-8")
    assert "No change since then" not in _render(state, AT + timedelta(hours=1), checkout.path)


def test_a_directory_name_that_is_not_utf8_shows_its_bytes(
    tmp_path: Path, checkout: Checkout
) -> None:
    blob = _git(checkout.path, "rev-parse", "HEAD:README.md")
    subprocess.run(
        ["git", "update-index", "--add", "--cacheinfo", b"100644," + blob.encode() + b",caf\xe9/x"],
        cwd=checkout.path, check=True,
    )  # fmt: skip
    _git(checkout.path, "commit", "--quiet", "-m", "latin-1 path")
    page = _render(_state(tmp_path), AT, checkout.path)
    assert "<code>caf\\xe9</code>" in page


def test_a_measurement_that_failed_is_not_dated_and_is_taken_again(
    tmp_path: Path, checkout: Checkout, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)

    def write(at: datetime, kept: Any) -> Any:
        return triage_architecture_cmd.write_architecture(
            triage_cmd._scope(SCOPE, None), state, now=at, warn=lambda m: None,
            checkout=Checkout(checkout.path), measurement=kept,
        )  # fmt: skip

    with monkeypatch.context() as broken:

        def fail(self: Checkout, commit: str) -> dict[str, int]:
            raise GitError("timed out")

        broken.setattr(Checkout, "line_counts_at", fail)
        failed = write(AT + timedelta(hours=1), None)
    page = failed.path.read_text("utf-8")
    assert _source(page, "code measured") == "never" and len(_entries(state)) == 1
    good = write(AT + timedelta(hours=2), failed.measured)
    assert len(_entries(state)) == 2
    assert _source(good.path.read_text("utf-8"), "code measured").startswith("<time")


def test_definition_changes_is_after_the_size_table_newest_first_and_appended_when_unnamed(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)
    _render(state, AT + timedelta(hours=1), checkout.path)
    _define(state, SUBSYSTEMS)
    page = _render(state, AT + timedelta(hours=2), checkout.path)
    assert page.index('id="size-table"') < page.index('id="definition-changes"')
    times = re.findall(r'<article class="change" data-entry="[^"]+"><h3><time datetime="([^"]+)"',
                       page)  # fmt: skip
    assert times == ["2026-12-31T10:41:00Z", "2026-12-31T09:41:00Z"]
    (state / "architecture").mkdir()
    (state / "architecture" / "manifest.yaml").write_text(
        "sections: [summary, subsystems, size-table]\n", encoding="utf-8"
    )
    page = _render(state, AT + timedelta(hours=3), checkout.path)
    assert page.index('id="size-table"') < page.index('id="definition-changes"')
    assert "the manifest does not name definition-changes" in page


def test_the_effect_rows_are_read_back_as_written(tmp_path: Path, checkout: Checkout) -> None:
    state = _state(tmp_path)
    _render(state, AT, checkout.path)
    _define(state, WIDER)
    _render(state, AT + timedelta(hours=1), checkout.path)
    latest = load_record(state).latest
    assert latest is not None and latest.effect is not None
    assert latest.effect.rows[-1] == Moved(
        name="Other", before=Counted(files=3, lines=9), after=Counted(files=2, lines=5)
    )


def test_figures_under_old_definitions_stay_hidden_when_measuring_again_fails(
    tmp_path: Path, checkout: Checkout
) -> None:
    state = _state(tmp_path)

    def write(at: datetime, clone: Path, kept: Any) -> Any:
        return triage_architecture_cmd.write_architecture(
            triage_cmd._scope(SCOPE, None), state, now=at, warn=lambda m: None,
            checkout=clone, measurement=kept,
        )  # fmt: skip

    good = write(AT, checkout.path, None)
    assert '<td class="n">15</td>' in good.path.read_text("utf-8")
    _define(state, WIDER)
    again = write(AT + timedelta(hours=1), tmp_path / "no-clone", good.measured)
    page = again.path.read_text("utf-8")
    assert again.measured is None and _source(page, "code measured") == "never"
    assert '<td class="n">15</td>' not in page
