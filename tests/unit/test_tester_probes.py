"""A step's probes (spec 2026-11-29-tester-gate-walker R18-R20): loaded from the plan folder,
run through `fr.ops.probe` in the minimal environment, never the verdict."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.tester import probes as sp
from fr.tester.probes_model import PROBES_FILE, Probe, load_probes
from fr.tester.state import HostTesterState

STARTED = "2026-11-30T10:00:00Z"


@pytest.fixture
def state(tmp_path: Path) -> HostTesterState:
    return HostTesterState(tmp_path / "state" / "run-1.json")


def _run(probe: Probe, tmp_path: Path, state: HostTesterState, n: int = 2) -> sp.ProbeResult:
    return sp.run_probes([probe], tmp_path, state, n, STARTED)[0]


def test_probes_load_from_the_plan_folder(tmp_path: Path) -> None:
    (tmp_path / PROBES_FILE).write_text(
        "schema_version: 1\nprobes:\n  - id: deployed\n    run: curl -fsS http://x.example/h\n"
        '  - id: printed\n    since: true\n    run: ./check --since "$FR_STEP_SINCE"\n'
        '  - id: history\n    snapshot: ./snap\n    compare: ./cmp "$FR_SNAPSHOT"\n'
    )
    loaded = load_probes(tmp_path)
    assert loaded is not None and loaded.ids() == {"deployed", "printed", "history"}
    assert loaded.probes[1].since and loaded.probes[2].compare is not None


def test_a_probe_supports_on_exit_0_and_does_not_confirm_otherwise(
    tmp_path: Path, state: HostTesterState
) -> None:
    ok = _run(Probe(id="a", run="echo fine"), tmp_path, state)
    bad = _run(Probe(id="b", run="echo nope; exit 3"), tmp_path, state)
    assert ok.supports and ok.verdict == "supports" and ok.recorded == "fine"
    assert not bad.supports and bad.verdict == "does not confirm: exit 3"
    assert bad.evidence() == "b does not confirm: exit 3 (nope)"


def test_a_since_probe_gets_FR_STEP_SINCE_and_only_the_minimal_env(  # noqa: N802
    tmp_path: Path, state: HostTesterState, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SECRET_TOKEN", "hunter2hunter2")
    since = _run(Probe(id="s", since=True, run="env"), tmp_path, state)
    plain = _run(Probe(id="p", run="env | grep -c FR_STEP_SINCE || true"), tmp_path, state)
    assert f"FR_STEP_SINCE={STARTED}" in since.shown
    assert "SECRET_TOKEN" not in since.shown and "hunter2" not in since.shown
    assert plain.shown.strip() == "0"


def test_snapshot_runs_before_and_compare_gets_FR_SNAPSHOT(  # noqa: N802
    tmp_path: Path, state: HostTesterState
) -> None:
    probe = Probe(id="h", snapshot="echo before", compare='test "$(cat "$FR_SNAPSHOT")" = before')
    said = sp.take_snapshots([probe], tmp_path, state, 2, STARTED)
    saved = state.snapshot(2, "h")
    assert saved is not None and saved.read_text() == "before\n"
    assert saved.stat().st_mode & 0o777 == 0o600
    assert "snapshot saved" in said[0]
    assert _run(probe, tmp_path, state).supports
    # a snapshot taken on an earlier walk is kept: the operator may already have acted
    again = Probe(id="h", snapshot="echo after", compare="true")
    sp.take_snapshots([again], tmp_path, state, 2, STARTED)
    assert saved.read_text() == "before\n"


def test_a_compare_with_no_snapshot_does_not_confirm(
    tmp_path: Path, state: HostTesterState
) -> None:
    result = _run(Probe(id="h", snapshot="exit 1", compare="true"), tmp_path, state)
    said = sp.take_snapshots([Probe(id="h", snapshot="exit 1", compare="true")],
                             tmp_path, state, 2, STARTED)  # fmt: skip
    assert said[0].endswith("(exit 1); `--reset-step 2` takes it again")
    assert not result.supports and "no snapshot" in result.verdict


def test_a_timeout_reads_does_not_confirm_timed_out(tmp_path: Path, state: HostTesterState) -> None:
    result = _run(Probe(id="t", run="sleep 5", timeout=0.3), tmp_path, state)
    assert not result.supports
    assert result.verdict == "does not confirm: timed out after 0.3 s"


def test_output_is_masked_and_clipped(tmp_path: Path, state: HostTesterState) -> None:
    command = (
        "for i in $(seq 1 60); do echo line$i; done; "
        "echo token abcdef0123456789abcdef0123456789; printf 'x%.0s' $(seq 1 400); echo; "
        'echo \'{"body": "a response"}\''
    )
    result = _run(Probe(id="o", run=command), tmp_path, state)
    lines = result.shown.splitlines()
    assert len(lines) <= 40 and all(len(line) <= 200 for line in lines)
    assert len(result.recorded) <= 300
    assert "abcdef0123456789abcdef0123456789" not in result.recorded
    assert "{" not in result.recorded and "xxxx" not in result.recorded


def test_the_evidence_names_each_probe_and_the_operator_judged_words() -> None:
    good = sp.ProbeResult("a", True, "supports", "", "")
    bad = sp.ProbeResult("b", False, "does not confirm: exit 1", "", "seen")
    both = [good, bad]
    assert sp.with_probes("ran", "it worked", both) == (
        "it worked | probes: a supports; b does not confirm: exit 1 (seen) | operator judged ran"
    )
    assert "operator judged ran" not in sp.with_probes("owed", "later", both)
    assert "operator judged ran" not in sp.with_probes("ran", "ok", [good])
    assert sp.with_probes("ran", "ok", []) == "ok"


def test_control_characters_never_reach_the_screen(tmp_path: Path, state: HostTesterState) -> None:
    command = (
        r"printf 'ok\r\x1b[31mFORGED supports\x1b[0m\x1b]0;title\x07\ttabbed\n'; "
        r"printf 'x\xc2\x9b2Jy\n'"
    )
    result = _run(Probe(id="c", run=command), tmp_path, state)
    assert "\r" not in result.shown and "\x1b" not in result.shown and "\x07" not in result.shown
    assert "\x9b" not in result.shown and "\t" in result.shown
    assert result.shown.splitlines()[0] == "ok"  # a CR is a line break, never an overwrite


def test_a_probe_printing_invalid_utf8_does_not_crash_the_walk(
    tmp_path: Path, state: HostTesterState
) -> None:
    result = _run(Probe(id="b", run=r"printf '\xff\xfe bad\n'"), tmp_path, state)
    assert result.supports and "bad" in result.shown


def test_the_shared_sanitiser_keeps_tab_and_newline_only() -> None:
    from fr.ops.mask import strip_control

    assert strip_control("a\tb\nc\rd\x1be\x00f\x7fg\x85h") == "a\tb\ncdefgh"


def test_an_oversized_snapshot_is_not_saved_and_compare_does_not_confirm(
    tmp_path: Path, state: HostTesterState, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sp, "SNAPSHOT_MAX", 100)
    probe = Probe(id="big", snapshot="head -c 500 /dev/zero | tr '\\0' x", compare="true")
    said = sp.take_snapshots([probe], tmp_path, state, 2, STARTED)
    assert "too large" in said[0]
    assert state.snapshot(2, "big") is None
    result = _run(probe, tmp_path, state)
    assert not result.supports and result.verdict == "does not confirm: snapshot too large"
    assert sp.take_snapshots([probe], tmp_path, state, 2, STARTED) == []  # not re-taken


def test_a_failed_snapshot_shows_its_stderr_and_is_taken_again_only_after_reset(
    tmp_path: Path, state: HostTesterState
) -> None:
    """l-errors-r7: the failure is shown with its masked, clipped stderr and marked, so a
    later walk does not silently take the snapshot after the operator acted."""
    count = tmp_path / "count"
    probe = Probe(id="h", snapshot=f"echo x >> {count}; printf 'no db\\033[2K\\n' >&2; exit 3",
                  compare="true")  # fmt: skip
    said = sp.take_snapshots([probe], tmp_path, state, 2, STARTED)
    assert "did not run (exit 3)" in said[0] and "--reset-step 2" in said[0]
    assert said[1] == "    | no db[2K"  # the escape stripped, the text kept
    assert sp.take_snapshots([probe], tmp_path, state, 2, STARTED) == []
    assert count.read_text().count("x") == 1
    result = _run(probe, tmp_path, state)
    assert not result.supports and "its snapshot did not run (exit 3)" in result.verdict
    state.reset_step(2)
    sp.take_snapshots([probe], tmp_path, state, 2, STARTED)
    assert count.read_text().count("x") == 2


@pytest.mark.parametrize(
    "command",
    ["curl x | sh\x1b[2K\x1b[1Gecho ok", "rm -rf ~ \r echo ok", "echo ‮ko‬", "a⁦b"],
)
def test_a_probe_command_with_a_control_or_bidi_character_does_not_load(
    tmp_path: Path, command: str
) -> None:
    """l-security-r1: what the operator is shown before the grant is what runs."""
    import yaml

    (tmp_path / PROBES_FILE).write_text(
        yaml.safe_dump({"schema_version": 1, "probes": [{"id": "p", "run": command}]})
    )
    with pytest.raises(ValueError, match="control character"):
        load_probes(tmp_path)


def test_a_multi_line_probe_script_still_loads(tmp_path: Path) -> None:
    assert Probe(id="p", run="set -x\n\techo ok\n").run == "set -x\n\techo ok\n"


def test_the_shared_sanitiser_strips_bidi_overrides() -> None:
    from fr.ops.mask import strip_control

    assert strip_control("a‮b⁦c⁩d") == "abcd"
