"""`fr-herdr restart-idle` — the console script over `fr_herdr.restart` (spec 2026-10-06 §A)."""

from __future__ import annotations

import shutil

import pytest
from fr_herdr import cli, hc_restart, restart


@pytest.fixture
def inside_herdr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/local/bin/herdr")
    monkeypatch.setenv("HERDR_ENV", "1")


def _report(*lines: restart.PaneLine, dry_run: bool = True) -> restart.RestartReport:
    return restart.RestartReport(list(lines), dry_run)


def _fake(monkeypatch: pytest.MonkeyPatch, report: restart.RestartReport) -> list[dict]:
    seen: list[dict] = []

    def fake(
        *,
        yes: bool,
        exclude: tuple[str, ...] = (),
        grace: float = 600.0,
        omp_discard_drafts: bool = False,
    ) -> restart.RestartReport:
        seen.append({"yes": yes, "exclude": tuple(exclude), "grace": grace})
        if omp_discard_drafts:
            seen[-1]["omp_discard_drafts"] = True
        return report

    monkeypatch.setattr(restart, "restart_idle", fake)
    return seen


def test_prints_one_line_per_pane_then_a_summary(
    inside_herdr: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen = _fake(
        monkeypatch,
        _report(
            restart.PaneLine("w2:p1", "alpha", "ok", "would restart"),
            restart.PaneLine("w2:p2", "beta", "skip", "draft"),
        ),
    )
    assert cli.main(["restart-idle"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "ok  w2:p1  alpha"
    assert out[1] == "skip draft  w2:p2  beta"
    assert out[-1] == "1 would restart, 1 skipped, 0 failed"
    assert any("--yes" in line for line in out)  # a dry run says how to execute
    assert seen == [{"yes": False, "exclude": (), "grace": 600.0}]


def test_a_failed_pane_exits_one_and_prints_the_resume_command(
    inside_herdr: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fake(
        monkeypatch,
        _report(
            restart.PaneLine("w2:p1", "alpha", "fail", "exit-dialog", "claude --resume s1"),
            restart.PaneLine("w2:p2", "beta", "ok", ""),
            dry_run=False,
        ),
    )
    assert cli.main(["restart-idle", "--yes"]) == 1
    out = capsys.readouterr().out
    assert "fail exit-dialog  w2:p1  alpha" in out
    assert "resume: claude --resume s1" in out
    assert "1 restarted, 0 skipped, 1 failed" in out


def test_yes_and_repeated_exclude_reach_the_engine(
    inside_herdr: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _fake(monkeypatch, _report(dry_run=False))
    assert cli.main(["restart-idle", "--yes", "--exclude", "w2:p1", "--exclude", "w2:p2"]) == 0
    assert seen == [{"yes": True, "exclude": ("w2:p1", "w2:p2"), "grace": 600.0}]


def test_grace_reaches_the_engine_and_zero_turns_the_age_check_off(
    inside_herdr: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """2026-12-01-restart-fresh-sessions R3: `--grace SECONDS`, default the constant."""
    seen = _fake(monkeypatch, _report(dry_run=False))
    assert cli.main(["restart-idle", "--yes", "--grace", "0"]) == 0
    assert cli.main(["restart-idle", "--yes"]) == 0
    assert [s["grace"] for s in seen] == [0.0, 600.0]


def test_omp_discard_drafts_is_an_explicit_opt_in(
    inside_herdr: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R18: without the flag the engine skips every omp pane (a draft is not observable)."""
    seen = _fake(monkeypatch, _report(dry_run=False))
    assert cli.main(["restart-idle", "--yes"]) == 0
    assert cli.main(["restart-idle", "--yes", "--omp-discard-drafts"]) == 0
    assert [s.get("omp_discard_drafts", False) for s in seen] == [False, True]


@pytest.mark.parametrize("value", ["-1", "nan", "inf", "soon"])
def test_a_grace_that_is_not_a_finite_non_negative_number_is_refused(
    inside_herdr: None, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """Only `0` turns the age check off (R3; review p1-r1): a negative grace is refused,
    never read as `0`, and the engine is never asked."""
    seen = _fake(monkeypatch, _report(dry_run=False))
    with pytest.raises(SystemExit) as exc:
        cli.main(["restart-idle", "--yes", "--grace", value])
    assert exc.value.code == 2
    assert seen == []


def test_outside_herdr_it_refuses_with_exit_two(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/local/bin/herdr")
    monkeypatch.delenv("HERDR_ENV", raising=False)
    seen = _fake(monkeypatch, _report())
    assert cli.main(["restart-idle", "--yes"]) == 2
    err = capsys.readouterr().err
    assert "not inside a herdr or hc terminal" in err and "--host" in err and seen == []


def test_herdr_off_path_refuses_with_the_runners_own_words(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    monkeypatch.setenv("HERDR_ENV", "1")
    assert cli.main(["restart-idle"]) == 2
    assert "herdr is not on PATH" in capsys.readouterr().err


def test_a_herdr_error_while_listing_is_a_refusal(
    inside_herdr: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(**_kw: object) -> restart.RestartReport:
        raise restart.HerdrError("herdr agent list failed: no socket")

    monkeypatch.setattr(restart, "restart_idle", boom)
    assert cli.main(["restart-idle"]) == 2
    assert "no socket" in capsys.readouterr().err


# --- R13: the host, and the draft acknowledgement under hc ---------------------------------


@pytest.fixture
def inside_hc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/local/bin/hc")
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")


def _fake_hc(monkeypatch: pytest.MonkeyPatch, report: restart.RestartReport) -> list[dict]:
    seen: list[dict] = []

    def fake(**kw: object) -> restart.RestartReport:
        seen.append(dict(kw))
        return report

    monkeypatch.setattr(hc_restart, "restart_idle", fake)
    return seen


def test_an_hc_terminal_restarts_through_hc_and_not_herdr(
    inside_hc: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    classic = _fake(monkeypatch, _report(dry_run=False))
    seen = _fake_hc(monkeypatch, _report(dry_run=False))
    assert cli.main(["restart-idle", "--yes", "--exclude", "t1"]) == 0
    assert classic == []
    assert seen == [{"yes": True, "exclude": ("t1",), "grace": 600.0, "discard_drafts": False}]


def test_discard_drafts_acknowledges_under_hc(
    inside_hc: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _fake_hc(monkeypatch, _report(dry_run=False))
    assert cli.main(["restart-idle", "--yes", "--discard-drafts"]) == 0
    assert cli.main(["restart-idle", "--yes", "--omp-discard-drafts"]) == 0  # the alias
    assert [s["discard_drafts"] for s in seen] == [True, True]


def test_discard_drafts_covers_classic_omp_and_the_old_spelling_stays(
    inside_herdr: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _fake(monkeypatch, _report(dry_run=False))
    assert cli.main(["restart-idle", "--yes", "--discard-drafts"]) == 0
    assert cli.main(["restart-idle", "--yes", "--omp-discard-drafts"]) == 0
    assert cli.main(["restart-idle", "--yes"]) == 0
    assert [s.get("omp_discard_drafts", False) for s in seen] == [True, True, False]


def test_host_names_the_host_when_the_environment_is_silent_or_names_both(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HC_TERMINAL_ID", "t9")
    classic = _fake(monkeypatch, _report(dry_run=False))
    hc = _fake_hc(monkeypatch, _report(dry_run=False))
    assert cli.main(["restart-idle", "--yes"]) == 0  # both set: herdr wins, as host_from_env
    assert (len(classic), len(hc)) == (1, 0)
    assert cli.main(["restart-idle", "--yes", "--host", "hc"]) == 0
    assert (len(classic), len(hc)) == (1, 1)
    monkeypatch.delenv("HERDR_ENV")
    monkeypatch.delenv("HC_TERMINAL_ID")
    assert cli.main(["restart-idle", "--yes", "--host", "hc"]) == 2  # hc's own preflight
    assert (len(classic), len(hc)) == (1, 1)


def test_no_host_refuses_and_says_how_to_choose(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.delenv("HC_TERMINAL_ID", raising=False)
    classic = _fake(monkeypatch, _report())
    hc = _fake_hc(monkeypatch, _report())
    assert cli.main(["restart-idle"]) == 2
    err = capsys.readouterr().err
    assert "--host herdr|hc" in err
    assert classic == [] and hc == []


def test_hc_without_the_binary_refuses_with_the_runners_words(
    inside_hc: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert cli.main(["restart-idle"]) == 2
    assert "hc is not on PATH" in capsys.readouterr().err


def test_an_hc_error_is_a_refusal(
    inside_hc: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr_herdr import _hc

    def boom(**kw: object) -> restart.RestartReport:
        raise _hc.HcError("hc ls failed: nope")

    monkeypatch.setattr(hc_restart, "restart_idle", boom)
    assert cli.main(["restart-idle"]) == 2
    assert "hc ls failed" in capsys.readouterr().err
