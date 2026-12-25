"""The history page, `fr triage history render` (spec 2026-10-05-triage-pages-goal, R8, §F)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from fr.cli import app
from fr.triage.fragments import Entry, Resolved
from fr.triage.history import GENERATED, REPLAY_SCRIPT, render_history
from fr.triage.model import Facts, Judgements
from fr.triage.snapshot import Snapshot, store_snapshot, take_snapshot
from typer.testing import CliRunner

from tests.unit.triage_board_fixtures import batch, busy, dispatch, facts, issue, j, judgements

SCOPE = "example-org/widgets"
CANCEL = {"kind": "cancel", "at": "2026-10-02T10:00:00Z", "reason": "no longer wanted"}
CLOSEOUT = {
    "kind": "closeout",
    "at": "2026-10-03T10:00:00Z",
    "runner": "fake",
    "handle": "h",
    "archived": 12,
}


def _finished(**kw: Any) -> tuple[Facts, Judgements]:
    """Waves 1 and 2 are finished; wave 3 is still live."""
    f = facts([issue(n) for n in range(1, 5)], **kw)
    jd = judgements(
        {f"widgets#{n}": j() for n in range(1, 5)},
        [
            batch("a", [1], wave=1, events=[dispatch("a"), CANCEL]),
            batch("b", [2], wave=2, events=[dispatch("b"), CLOSEOUT]),
            batch("b2", [3], wave=2, events=[dispatch("b2"), CANCEL]),
            batch("c", [4], wave=3, events=[dispatch("c")]),
        ],
    )
    return f, jd


def _snapshots(f: Facts, jd: Judgements, n: int) -> list[tuple[datetime, Snapshot]]:
    base = datetime(2026, 9, 25, 9, 0, tzinfo=UTC)
    return [
        (base + timedelta(days=step), take_snapshot(f, jd, acceptance=None)) for step in range(n)
    ]


def _resolved(*entries: Entry, fragments: dict[str, str] | None = None) -> Resolved:
    return Resolved(order=list(entries) or [Entry(g) for g in GENERATED], fragments=fragments or {})


def _page(f: Facts, jd: Judgements, *, snaps: int = 2, resolved: Resolved | None = None) -> str:
    return render_history(
        f, jd, snapshots=_snapshots(f, jd, snaps), resolved=resolved or _resolved(), notes=[]
    )


def test_the_history_page_opens_with_its_nav_and_goal() -> None:
    page = _page(*_finished())
    assert 'aria-current="page"' in page
    assert re.search(r'<a [^>]*href="history.html"[^>]*aria-current="page"', page)
    assert 'class="goal">How did we get here?<' in page
    assert "<title>History · example-org--widgets</title>" in page


def _waves_section(page: str) -> str:
    return page[page.index('id="finished-waves"') :]


def test_finished_waves_are_one_table_row_per_wave() -> None:
    page = _page(*_finished())
    sect = _waves_section(page)
    assert "history-wave-tab" not in sect
    heads = re.findall(r"<th(?: [^>]*)?>(.*?)</th>", sect[: sect.index("</thead>")], re.S)
    assert heads == [
        "Wave", "First dispatch", "End", "Merged / cancelled / other", "Wall time", "CI cycles",
        "Longest batch",
    ]  # fmt: skip
    rows = re.findall(r'<tr class="wave-row" data-wave="(\d+)">(.*?)</tr>', sect, re.S)
    assert [r[0] for r in rows] == ["1", "2"]  # wave 3 still has live work
    one = rows[0][1]
    assert "2026-10-01 10:00 UTC" in one and "2026-10-02 10:00 UTC" in one
    assert "0 / 1 / 0" in one and "1d 0h" in one
    assert "<td>—</td>" in one  # no queue report: no CI cycles


def test_a_wave_row_expands_to_its_batches_report_and_time() -> None:
    from fr.triage.dwell import Entry, Ledger
    from fr.triage.wave_report import PrReport, WaveReport

    f, jd = _finished()
    t = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
    entry = Entry(
        column="running", column_since=t, column_first_seen=True,
        wait=None, wait_since=t, wait_first_seen=True,
    )  # fmt: skip
    ledger = Ledger(batches={"a": entry})
    # a record names no wave (gates-and-queue R34): the report is wave 1's by its batch "a"
    report = WaveReport("example-org/widgets", (PrReport("a", "landed", cycles=2),))
    page = render_history(
        f, jd, snapshots=[], resolved=_resolved(), notes=[], reports=[report], ledger=ledger,
        rendered_at=datetime(2026, 10, 2, 10, 0, tzinfo=UTC),
    )  # fmt: skip
    sect = _waves_section(page)
    btn = re.search(r'<button[^>]*aria-controls="(wave-detail-1)"[^>]*>', sect)
    assert btn and 'aria-expanded="false"' in btn.group(0)
    start = sect.index('<tr class="wave-detail" id="wave-detail-1" hidden>')
    mid = sect.index('<tr class="wave-detail" id="wave-detail-2" hidden>')
    one, two = sect[start:mid], sect[mid:]
    assert 'data-batch="a"' in one  # the batch table
    assert '<div class="wave-report">' in one  # the report
    # its table keeps out of the waves table's sizing, or the page is wider than a phone
    css = (
        r"\.wave-detail \.wave-report \.wave-scroll \{ width: 0; min-width: min\(100%, calc\(100vw"
    )
    assert re.search(css, page)
    assert 'class="wave-time-block"' in one  # the time
    assert "No queue report" in two and "No time measured" in two


def test_between_waves_reports_fold_after_the_table_per_repo() -> None:
    from fr.triage.wave_report import PrReport, WaveReport

    def rep(repo: str, key: str) -> WaveReport:
        return WaveReport(repo, (PrReport(key, "landed"),))

    f, jd = _finished()
    page = render_history(
        f, jd, snapshots=[], resolved=_resolved(), notes=[],
        reports=[rep("a/one", "early"), rep("b/two", "bee"), rep("a/one", "late")],
    )  # fmt: skip
    sect = _waves_section(page)
    m = re.search(r'<details id="between-waves" class="fold">(.*?)</details>', sect, re.S)
    assert m and sect.index("</table>") < m.start()
    # R3: the fold holds what the Batches page dropped — the older reports, never the newest
    # per repo, which Batches still shows.
    assert "early" in m.group(1) and "late" not in m.group(1) and "bee" not in m.group(1)


def test_with_no_older_between_waves_report_there_is_no_fold() -> None:
    from fr.triage.wave_report import PrReport, WaveReport

    f, jd = _finished()
    page = render_history(
        f, jd, snapshots=[], resolved=_resolved(), notes=[],
        reports=[WaveReport("a/one", (PrReport("sole-report-key", "landed"),))],
    )  # fmt: skip
    assert 'id="between-waves"' not in page and "sole-report-key" not in page


def test_an_unreadable_host_id_is_a_note_and_the_page_still_renders(
    tmp_path: Path, monkeypatch: Any
) -> None:
    import fr.commands.triage_history_cmd as cmd
    from fr.triage.errors import TriageError

    def boom(_scope: object) -> str:
        raise TriageError("host-id unreadable")

    monkeypatch.setattr(cmd, "scope_id", boom)
    state = _state(tmp_path)
    result = _run(state)
    assert result.exit_code == 0, result.output
    page = (state / "history.html").read_text(encoding="utf-8")
    assert "host-id unreadable" in page and 'id="finished-waves"' in page


def test_an_unreadable_dwell_ledger_is_a_note_and_the_page_still_renders(tmp_path: Path) -> None:
    state = _state(tmp_path)
    (state / "dwell.json").write_text("not json", encoding="utf-8")
    result = _run(state)
    assert result.exit_code == 0, result.output
    page = (state / "history.html").read_text(encoding="utf-8")
    assert "dwell times start over" in page and 'id="finished-waves"' in page


def test_batch_links_point_at_the_board() -> None:
    page = _page(*_finished())
    sect = page[page.index('id="finished-waves"') :]
    assert 'href="backlog.html#batch-a"' in sect and 'href="backlog.html#batch-b"' in sect
    assert 'href="#batch-' not in sect


def test_with_no_finished_wave_the_page_says_so() -> None:
    f, jd = busy()
    page = _page(f, jd)
    sect = page[
        page.index('id="finished-waves"') : page.index(
            "</section>", page.index('id="finished-waves"')
        )
    ]
    assert "No wave is finished yet" in sect
    assert "data-tabs" not in sect and "<table" not in sect


def test_manifest_fragments_render_at_their_position() -> None:
    f, jd = _finished()
    resolved = _resolved(
        Entry("replay"),
        Entry("note.html", "Old story", True),
        Entry("finished-waves"),
        fragments={"note.html": "<p>FRAG</p>"},
    )
    page = _page(f, jd, resolved=resolved)
    at = [page.index(x) for x in ('id="replay"', "FRAG", 'id="finished-waves"')]
    assert at == sorted(at)
    assert '<details id="fragment-note-html" class="fold">' in page and "Old story" in page


# ------------------------------------------------------------------ the command


def _state(tmp_path: Path) -> Path:
    state = tmp_path / "state"
    state.mkdir()
    f, jd = _finished()
    (state / "facts.json").write_text(json.dumps(f.to_json()), encoding="utf-8")
    (state / "judgements.yaml").write_text(
        yaml.safe_dump(jd.model_dump(mode="json", by_alias=True, exclude_none=True)),
        encoding="utf-8",
    )
    return state


def _run(state: Path, *extra: str):  # type: ignore[no-untyped-def]
    return CliRunner().invoke(
        app, ["triage", "history", "render", "--repo", SCOPE, "--dir", str(state), *extra]
    )


def test_the_command_writes_history_html_and_prints_the_path(tmp_path: Path) -> None:
    state = _state(tmp_path)
    f, jd = _finished()
    for step in range(2):
        snap = take_snapshot(f, jd, acceptance=None).model_copy(update={"figures": {"open": step}})
        store_snapshot(state, snap, datetime(2026, 9, 25 + step, 9, 0, tzinfo=UTC))
    result = _run(state)
    assert result.exit_code == 0, result.output
    out = state / "history.html"
    assert out.is_file() and str(out) in result.output.replace("\n", "")
    page = out.read_text(encoding="utf-8")
    assert len(_replay_json(page)["snapshots"]) == 2
    assert 'class="wave-row" data-wave="2"' in page


def test_the_command_reads_the_history_manifest(tmp_path: Path) -> None:
    state = _state(tmp_path)
    hdir = state / "history"
    hdir.mkdir()
    (hdir / "manifest.yaml").write_text(
        "sections:\n  - timeline\n  - finished-waves\n  - fragment: why.html\n    title: Why\n"
        "    collapsed: true\n  - gone.html\n  - waves\n",
        encoding="utf-8",
    )
    (hdir / "why.html").write_text("<p>WHY</p>", encoding="utf-8")
    result = _run(state)
    assert result.exit_code == 0, result.output
    page = (state / "history.html").read_text(encoding="utf-8")
    assert "<p>WHY</p>" in page and "gone.html" in page
    assert "`waves`, which is now on the Backlog page" in page


def test_the_command_refuses_a_malformed_fragment_and_writes_nothing(tmp_path: Path) -> None:
    state = _state(tmp_path)
    hdir = state / "history"
    hdir.mkdir()
    (hdir / "manifest.yaml").write_text("sections:\n  - bad.html\n", encoding="utf-8")
    (hdir / "bad.html").write_text("<div>open", encoding="utf-8")
    result = _run(state)
    assert result.exit_code == 2 and "bad.html" in result.output
    assert not (state / "history.html").exists()


def test_the_command_without_facts_names_collect(tmp_path: Path) -> None:
    state = tmp_path / "empty"
    state.mkdir()
    result = _run(state)
    assert result.exit_code == 2 and "collect" in result.output


def test_a_wave_whose_batches_were_all_cancelled_is_labelled_cancelled() -> None:
    """gh#1000: such a wave is finished (nothing in it will merge), but it delivered
    nothing, so it is not shown as if it had."""
    page = _page(*_finished())
    sect = page[page.index('id="finished-waves"') :]
    assert re.search(r'data-wave="1">.*?Wave 1</button> · cancelled', sect, re.S)
    assert not re.search(r"Wave 2</button> · cancelled", sect)


# ------------------------------------------------------- folds and the PR column (R9, R16)


def test_archived_notes_fold_is_closed_and_holds_the_three_fragments(tmp_path: Path) -> None:
    from fr.triage.fragments import resolve_manifest

    from tests.unit.triage_board_fixtures import element_by_id

    d = tmp_path / "history"
    d.mkdir()
    (d / "manifest.yaml").write_text(
        "sections:\n  - replay\n  - finished-waves\n  - fold: Archived notes (2026-10-02)\n"
        "    entries: [x.html, y.html, z.html]\n",
        encoding="utf-8",
    )
    for n in "xyz":
        (d / f"{n}.html").write_text(f"<p>note {n}</p>", encoding="utf-8")
    page = _page(*_finished(), resolved=resolve_manifest(d, GENERATED))
    fold_id = re.search(r'<details id="(fragment-archived-notes[^"]*)" class="fold"([^>]*)>', page)
    assert fold_id and "open" not in fold_id.group(2)  # closed to start with
    fold = element_by_id(page, fold_id.group(1))
    assert "Archived notes (2026-10-02)" in fold and '<span class="count">3</span>' in fold
    assert fold.index("note x") < fold.index("note y") < fold.index("note z")
    # nothing of the three lies outside its fold
    assert page.count("note x") == page.count("note y") == page.count("note z") == 1
    assert fold.count('data-fragment="') == page.count('data-fragment="') == 3


def _with_prs() -> tuple[Facts, Judgements]:
    from tests.unit.triage_board_fixtures import pr

    merged = pr(
        21, "feat/batch-a", state="MERGED", merged_at="2026-10-02T09:30:00Z",
        created_at="2026-10-01T11:00:00Z", title="Ship <a>",
    )  # fmt: skip
    return _finished(batch_prs=[merged])


def test_a_finished_batch_with_a_merged_pr_shows_link_title_and_merge_date() -> None:
    page = _page(*_with_prs())
    sect = page[page.index('id="finished-waves"') :]
    row = re.search(r'<tr data-batch="a"[^>]*>.*?</tr>', sect, re.S)
    assert row
    cell = re.search(r'<td data-label="PR">(.*?)</td>', row.group(0), re.S)
    assert cell
    assert 'href="https://github.com/example-org/widgets/pull/21"' in cell.group(1)
    assert "#21" in cell.group(1) and "Ship &lt;a&gt;" in cell.group(1)
    assert "2026-10-02 09:30 UTC" in cell.group(1)


def test_a_finished_batch_with_no_pr_shows_a_dash() -> None:
    page = _page(*_with_prs())
    sect = page[page.index('id="finished-waves"') :]
    row = re.search(r'<tr data-batch="b"[^>]*>.*?</tr>', sect, re.S)
    assert row and '<td data-label="PR">—</td>' in row.group(0)
    assert "<th>PR</th>" in sect


def test_the_backlog_wave_table_has_no_pr_column() -> None:
    from fr.triage.render import render_backlog

    assert "<th>PR</th>" not in render_backlog(*_finished())


# ------------------------------------------------------------------ replay, layout, archive


def _replay_json(page: str) -> dict[str, Any]:
    m = re.search(r'<script type="application/json" id="replay-data">(.*?)</script>', page, re.S)
    assert m, "no replay data block"
    return json.loads(m.group(1))  # type: ignore[no-any-return]


def test_there_is_no_snapshot_timeline_section() -> None:
    page = _page(*_finished(), snaps=3)
    assert 'id="snapshot-timeline"' not in page and "Snapshot timeline" not in page
    assert 'id="replay"' in page
    assert len(_replay_json(page)["snapshots"]) == 3


def test_the_nav_links_replay_waves_and_archive_and_the_replay_is_open() -> None:
    page = _page(*_finished())
    nav = re.search(r'<nav class="sticky"[^>]*>(.*?)</nav>', page, re.S)
    assert nav
    assert re.findall(r'href="#([a-z-]+)"', nav.group(1)) == ["replay", "finished-waves", "archive"]
    replay = page[page.index('<section id="replay"') :]
    assert "<details" not in replay[: replay.index("</section>")]  # open, not folded
    assert 'type="range"' in page and 'id="replay-step"' in page
    assert '<option value="21600" selected>6 hours</option>' in page
    assert "<noscript>" in page


def test_archive_lists_history_archive_html_newest_first_as_relative_links() -> None:
    f, jd = _finished()
    page = render_history(
        f, jd, snapshots=[], resolved=_resolved(), notes=[],
        archives=["2026-09-01.html", "2026-10-02.html"],
    )  # fmt: skip
    sect = page[page.index('<section id="archive"') :]
    links = re.findall(r'href="(history/archive/[^"]+)"', sect)
    assert links == ["history/archive/2026-10-02.html", "history/archive/2026-09-01.html"]


def test_archive_with_none_says_no_archived_pages() -> None:
    page = _page(*_finished())
    assert "No archived pages." in page[page.index('<section id="archive"') :]


def test_the_command_lists_the_archive_files_and_does_not_splice_them(tmp_path: Path) -> None:
    state = _state(tmp_path)
    arch = state / "history" / "archive"
    arch.mkdir(parents=True)
    (arch / "2026-10-02.html").write_text("<p>FROZEN TEXT</p>", encoding="utf-8")
    (arch / "notes.txt").write_text("ignored", encoding="utf-8")
    assert _run(state).exit_code == 0
    page = (state / "history.html").read_text(encoding="utf-8")
    assert 'href="history/archive/2026-10-02.html"' in page
    assert "FROZEN TEXT" not in page and "notes.txt" not in page


def test_the_timeline_name_in_an_old_manifest_still_places_the_replay(tmp_path: Path) -> None:
    state = _state(tmp_path)
    hdir = state / "history"
    hdir.mkdir()
    (hdir / "manifest.yaml").write_text(
        "sections:\n  - finished-waves\n  - timeline\n  - archive\n", encoding="utf-8"
    )
    result = _run(state)
    assert result.exit_code == 0, result.output
    page = (state / "history.html").read_text(encoding="utf-8")
    assert page.index('id="finished-waves"') < page.index('id="replay"')
    assert "manifest names `timeline`, now `replay`" in page


def test_the_replay_block_escapes_lt_gt_amp() -> None:
    f, jd = _finished()
    jd = jd.model_copy(
        update={
            "batches": [
                jd.batches[0].model_copy(update={"title": "</script><b>&"}),
                *jd.batches[1:],
            ]
        }
    )
    page = _page(f, jd)
    m = re.search(r'id="replay-data">(.*?)</script>', page, re.S)
    assert m
    raw = m.group(1)
    assert "<" not in raw and ">" not in raw and "&" not in raw
    assert "\\u003c/script\\u003e\\u003cb\\u003e\\u0026" in raw
    titles = {b["title"] for b in json.loads(raw)["batches"]}
    assert "</script><b>&" in titles
    assert page.count("</script>") == page.count("<script")  # no title closed a block


def test_two_renders_of_the_same_inputs_are_byte_identical() -> None:
    f, jd = _finished()
    now = datetime(2026, 10, 5, 9, 0, tzinfo=UTC)

    def go() -> str:
        return render_history(
            f, jd, snapshots=_snapshots(f, jd, 3), resolved=_resolved(), notes=[], rendered_at=now
        )

    assert go() == go()


def test_the_replay_script_writes_values_as_text_and_panels_only_as_markup() -> None:
    assert REPLAY_SCRIPT.count("innerHTML") == 1
    assert re.search(r"\.innerHTML\s*=\s*[\w.\[\]]*panel", REPLAY_SCRIPT)
    assert "textContent" in REPLAY_SCRIPT
    assert "insertAdjacentHTML" not in REPLAY_SCRIPT and "document.write" not in REPLAY_SCRIPT


def test_the_replay_script_parses(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        import pytest

        pytest.skip("node is not installed")
    script = tmp_path / "replay.js"
    script.write_text(REPLAY_SCRIPT, encoding="utf-8")
    done = subprocess.run([node, "--check", str(script)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def _latest_snapshot_js() -> str:
    m = re.search(r"function latestSnapshot\(.*?\n  \}\n", REPLAY_SCRIPT, re.S)
    assert m, "REPLAY_SCRIPT defines latestSnapshot(snapshots, at)"
    return m.group(0)


def test_the_panel_shows_the_latest_snapshot_at_or_before_the_slider(tmp_path: Path) -> None:
    """R8: between ticks the panel shows the latest earlier snapshot, not nothing."""
    node = shutil.which("node")
    if node is None:
        import pytest

        pytest.skip("node is not installed")
    probe = tmp_path / "probe.js"
    probe.write_text(
        "function ms(t) { return Date.parse(t); }\n"
        + _latest_snapshot_js()
        + "var s = [{at: '2026-10-01T00:00:00Z'}, {at: '2026-10-03T00:00:00Z'}];\n"
        "var out = [ms('2026-09-30T00:00:00Z'), ms('2026-10-01T00:00:00Z'),"
        " ms('2026-10-02T12:00:00Z'), ms('2026-10-05T00:00:00Z')]"
        ".map(function (t) { var x = latestSnapshot(s, t); return x ? x.at : null; });\n"
        "console.log(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    done = subprocess.run([node, str(probe)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [
        None, "2026-10-01T00:00:00Z", "2026-10-01T00:00:00Z", "2026-10-03T00:00:00Z",
    ]  # fmt: skip


def _js_function(name: str) -> str:
    m = re.search(rf"function {name}\(.*?\n  \}}\n", REPLAY_SCRIPT, re.S)
    assert m, f"REPLAY_SCRIPT defines {name}(...) at the IIFE's top level"
    return m.group(0)


def _probe(tmp_path: Path, names: list[str], body: str) -> Any:
    """Run *body* under node beside the named functions of REPLAY_SCRIPT; return its JSON."""
    node = shutil.which("node")
    if node is None:
        import pytest

        pytest.skip("node is not installed")
    probe = tmp_path / "probe.js"
    probe.write_text(
        "function ms(t) { return Date.parse(t); }\n"
        + "".join(_js_function(n) for n in names)
        + body,
        encoding="utf-8",
    )
    done = subprocess.run([node, str(probe)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _t(hours: int) -> str:
    return f"2026-10-{1 + hours // 24:02d}T{hours % 24:02d}:00:00Z"


def test_covering_picks_the_span_at_the_moment_and_none_in_a_gap_or_after_the_end(
    tmp_path: Path,
) -> None:
    """R4: a card is on the board only while a span covers the moment; a boundary belongs
    to the span that starts there."""
    spans = [
        ["proposed", _t(0), _t(10), False, ""],
        ["running", _t(10), _t(20), True, ""],
        ["done", _t(30), _t(40), True, ""],  # a gap from hour 20 to 30
    ]
    probe = (
        f"var spans = {json.dumps(spans)};\n"
        "var out = [0, 5, 10, 15, 20, 25, 30, 40, 41].map(function (h) {\n"
        "  var at = Date.parse('2026-10-01T00:00:00Z') + h * 3600000;\n"
        "  var s = covering(spans, at); return s ? s[0] : null; });\n"
        "console.log(JSON.stringify(out));\n"
    )
    assert _probe(tmp_path, ["covering"], probe) == [
        "proposed", "proposed", "running", "running", "running", None,
        "done", "done", None,
    ]  # fmt: skip


def test_the_wall_time_text_has_a_dash_before_dispatch_and_a_tilde_when_approximate(
    tmp_path: Path,
) -> None:
    """R5: the wall time is `—` before dispatch, `≈` when the span is rebuilt or the batch
    has ended on an approximate end, and stops at the batch's end."""
    cases = [
        # (batch, span exact, hour)
        ({"dispatch": None, "end": None, "end_approx": False}, True, 5),
        ({"dispatch": _t(2), "end": None, "end_approx": False}, True, 1),
        ({"dispatch": _t(2), "end": None, "end_approx": False}, True, 5),
        ({"dispatch": _t(2), "end": None, "end_approx": False}, False, 5),
        ({"dispatch": _t(2), "end": _t(4), "end_approx": False}, True, 30),
        ({"dispatch": _t(2), "end": _t(4), "end_approx": True}, True, 30),
        ({"dispatch": _t(2), "end": _t(4), "end_approx": True}, True, 3),
        ({"dispatch": _t(0), "end": None, "end_approx": False}, True, 50),
    ]
    probe = (
        f"var cases = {json.dumps(cases)};\n"
        "var out = cases.map(function (c) {\n"
        "  var at = Date.parse('2026-10-01T00:00:00Z') + c[2] * 3600000;\n"
        "  return wallText(c[0], ['running', '', '', c[1], ''], at); });\n"
        "console.log(JSON.stringify(out));\n"
    )
    assert _probe(tmp_path, ["span", "wallText"], probe) == [
        "\u2014", "\u2014", "3h 0m", "\u2248 3h 0m", "2h 0m", "\u2248 2h 0m", "1h 0m",
        "2d 2h",
    ]  # fmt: skip


def test_next_change_steps_between_boundaries_and_every_step_clamps_to_the_range(
    tmp_path: Path,
) -> None:
    """R7: `next change` jumps to the adjacent boundary and stays put at the ends; a fixed
    step never leaves [0, total]."""
    probe = (
        "var b = [0, 100, 200, 300];\n"
        "var out = [\n"
        "  stepTo(b, 300, 100, 1, 'next'), stepTo(b, 300, 150, 1, 'next'),\n"
        "  stepTo(b, 300, 300, 1, 'next'), stepTo(b, 300, 100, -1, 'next'),\n"
        "  stepTo(b, 300, 150, -1, 'next'), stepTo(b, 300, 0, -1, 'next'),\n"
        "  stepTo([], 300, 120, 1, 'next'),\n"
        "  stepTo(b, 300, 10, -1, '3600'), stepTo(b, 300, 250, 1, '3600'),\n"
        "  stepTo(b, 300, 100, 1, '50'), stepTo(b, 300, 100, -1, '50'),\n"
        "];\n"
        "console.log(JSON.stringify(out));\n"
    )
    assert _probe(tmp_path, ["stepTo"], probe) == [200, 200, 300, 0, 100, 0, 120, 0, 300, 150, 50]


def test_the_legend_lists_only_waves_on_the_board_that_have_started(tmp_path: Path) -> None:
    """R6: a wave is a chip only when one of its batches is on the board and it has begun;
    an ended wave stops counting at its end."""
    waves = [
        {"wave": "1", "first": _t(0), "end": _t(5)},
        {"wave": "2", "first": _t(10), "end": None},
        {"wave": "3", "first": _t(1), "end": None},
        {"wave": "4", "first": _t(20), "end": None},
    ]
    probe = (
        f"var waves = {json.dumps(waves)};\n"
        "var on = {'1': true, '2': true, '4': true};\n"
        "var at = Date.parse('2026-10-01T00:00:00Z') + 12 * 3600000;\n"
        "console.log(JSON.stringify(legendWaves(waves, on, at)));\n"
    )
    assert _probe(tmp_path, ["span", "legendWaves"], probe) == ["Wave 1: 5h 0m", "Wave 2: 2h 0m"]


def test_a_waves_detail_shows_only_its_own_prs_of_a_record_two_waves_share() -> None:
    """p7-r2: a continuous record holds PRs of several waves; each finished wave's detail
    shows only its own batches' PRs, headed with that wave, never the whole table."""
    from fr.triage.wave_report import PrReport, WaveReport

    f, jd = _finished()
    shared = WaveReport(
        "example-org/widgets",
        (PrReport("a", "landed", cycles=2), PrReport("b", "landed", cycles=1),
         PrReport("c", "landed", cycles=5)),
    )  # fmt: skip
    page = render_history(
        f, jd, snapshots=[], resolved=_resolved(), notes=[], reports=[shared],
        rendered_at=datetime(2026, 10, 2, 10, 0, tzinfo=UTC),
    )  # fmt: skip
    sect = _waves_section(page)
    start = sect.index('<tr class="wave-detail" id="wave-detail-1" hidden>')
    mid = sect.index('<tr class="wave-detail" id="wave-detail-2" hidden>')
    one, two = sect[start:mid], sect[mid:]

    def keys(html: str) -> list[str]:
        return re.findall(r'<td class="mono">([^<]+)</td>', html)

    assert keys(one) == ["a"] and "example-org/widgets, wave 1" in one
    assert keys(two) == ["b"] and "example-org/widgets, wave 2" in two
    assert "between waves" not in sect


def test_the_history_report_table_scrolls_inside_its_own_box() -> None:
    """triage-board-fixes R9: the wave's report on the History page is in `.wave-scroll`."""
    from fr.triage.wave_report import PrReport, WaveReport

    f, jd = _finished()
    report = WaveReport("example-org/widgets", (PrReport("a", "landed", cycles=2),))
    page = render_history(
        f, jd, snapshots=[], resolved=_resolved(), notes=[], reports=[report],
        rendered_at=datetime(2026, 10, 2, 10, 0, tzinfo=UTC),
    )  # fmt: skip
    start = page.index('<div class="wave-report">')
    report_html = page[start : page.index("</div>", page.index("</table>", start)) + 6]
    assert re.search(r'<div class="wave-scroll"><table>.*?</table></div>', report_html, re.S)
