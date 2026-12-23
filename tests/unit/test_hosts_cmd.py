"""`fr hosts check` through the CLI (spec 2026-12-batch-station-bindings R7, R9): exits, what it
prints and what it never does. The runners are the installed ones; the prober is a fake reached
through `fr.bindings.prober_for`, behind the real probe cache."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fr import bindings
from fr.bindings.probe import ProbeResult
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo

runner = CliRunner()

GOOD = """\
schema_version: 1
spaces: [example-org/demo]
bindings:
  developer:
    - {runner: herdr, harness: opencode, model: prov/live}
"""


class _Prober:
    def __init__(self, verdict: str = "live", detail: str = "") -> None:
        self.verdict, self.detail = verdict, detail
        self.asked: list[str] = []

    def probe(self, model: str) -> ProbeResult:
        self.asked.append(model)
        return ProbeResult(self.verdict, self.detail, None, 0.0)  # type: ignore[arg-type]

    def catalogue(self, provider: str) -> list[object]:
        return []


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = make_repo(tmp_path)
    git(root, "remote", "set-url", "origin", "git@github.com:example-org/demo.git")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("FR_MODELS_CACHE_DIR", str(tmp_path / "models-cache"))
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    return root


@pytest.fixture
def prober(monkeypatch: pytest.MonkeyPatch) -> _Prober:
    fake = _Prober()
    monkeypatch.setattr(bindings, "prober_for", lambda harness: fake)
    return fake


def _host(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "xdg" / "fr" / "hosts.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _check(*args: str) -> tuple[int, str]:
    done = runner.invoke(app, ["hosts", "check", *args])
    return done.exit_code, done.output


@pytest.mark.usefixtures("repo", "prober")
def test_no_host_file_says_so_with_its_path_and_exits_zero(tmp_path: Path) -> None:
    code, out = _check()
    assert code == 0, out
    assert "no host file" in out and str(tmp_path / "xdg" / "fr" / "hosts.yaml") in out


@pytest.mark.usefixtures("repo", "prober")
def test_a_working_host_exits_zero_with_the_unstaffed_and_served_lines(tmp_path: Path) -> None:
    _host(tmp_path, GOOD)
    code, out = _check()
    assert code == 0, out
    assert "developer #1: herdr / opencode / prov/live — ok (model live)" in out
    unstaffed = next(line for line in out.splitlines() if line.startswith("unstaffed here:"))
    assert "product-owner" in unstaffed and "engine" not in unstaffed
    assert "example-org/demo is one this host serves" in out


@pytest.mark.usefixtures("repo", "prober")
def test_a_refused_binding_exits_one_naming_what_to_change(tmp_path: Path) -> None:
    _host(tmp_path, GOOD + "    - {runner: cncd, harness: opencode, model: prov/live}\n")
    code, out = _check()
    assert code == 1, out
    assert "developer #2: cncd / opencode / prov/live — refused" in out
    assert "no SessionMessenger" in out


@pytest.mark.usefixtures("repo", "prober")
def test_a_malformed_host_file_exits_two(tmp_path: Path) -> None:
    _host(tmp_path, GOOD + "colour: blue\n")
    code, out = _check()
    assert code == 2 and "`colour`: unknown key" in out


@pytest.mark.usefixtures("prober")
def test_a_malformed_repo_stations_file_exits_two(repo: Path, tmp_path: Path) -> None:
    _host(tmp_path, GOOD)
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "stations.yaml").write_text("schema_version: 1\nstations: {x: {limit: 0}}\n")
    code, out = _check()
    assert code == 2 and "`stations.x.limit`" in out
    (tmp_path / "xdg" / "fr" / "hosts.yaml").unlink()
    code, out = _check()
    assert code == 2 and "`stations.x.limit`" in out, "a bad file is an error on every host"


@pytest.mark.usefixtures("prober")
def test_text_from_a_file_cannot_reorder_or_colour_what_is_printed(repo: Path) -> None:
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "stations.yaml").write_text(
        'schema_version: 1\nstations: {"\\u202eevil\\u2066\\e[31m": {}}\n'
    )
    code, out = _check()
    assert code == 2 and "\\u202eevil\\u2066\\x1b[31m" in out
    assert not {"\u202e", "\u2066", "\x1b"} & set(out)


@pytest.mark.usefixtures("prober")
@pytest.mark.parametrize(
    "text",
    [
        b"- a\n",
        b"\xff\xfe\n",
        b"schema_version: [\n",
        b"schema_version: 3\ndefault: 2026-13-45\n",
        b"schema_version: 3\ndefault: " + b"[" * 3000 + b"]" * 3000,
        b"schema_version: 3\nprofiles:\n  - dev: {reach: ['https://x']}\n",
        b"schema_version: 3\nprofiles: {dev: x}\n",
    ],
    ids=[
        "not-a-mapping",
        "not-text",
        "not-yaml",
        "bad-date",
        "too-deep",
        "profiles-a-list",
        "profile-a-word",
    ],
)
def test_unusable_profile_declarations_exit_two_naming_the_file(
    repo: Path, tmp_path: Path, text: bytes
) -> None:
    _host(tmp_path, GOOD)
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "profiles.yaml").write_bytes(text)
    code, out = _check()
    assert code == 2 and ".fr/profiles.yaml" in out, out


@pytest.mark.usefixtures("repo", "prober")
def test_a_space_the_host_does_not_serve_is_said(tmp_path: Path) -> None:
    _host(tmp_path, GOOD.replace("example-org/demo", "example-org/other"))
    code, out = _check()
    assert code == 0 and "example-org/demo is not in this host's `spaces:`" in out


@pytest.mark.usefixtures("repo", "prober")
def test_under_stealth_the_served_space_is_the_tracking_ref(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.stations import resolve

    monkeypatch.setattr(resolve, "space_name", lambda root: "example-org/track@main")
    _host(tmp_path, GOOD.replace("[example-org/demo]", "[example-org/track@main]"))
    code, out = _check()
    assert code == 0 and "example-org/track@main is one this host serves" in out


@pytest.mark.usefixtures("repo", "prober")
def test_json_carries_the_same_facts(tmp_path: Path) -> None:
    _host(tmp_path, GOOD + "    - {runner: cncd, harness: claude-code, model: claude-x}\n")
    code, out = _check("--json")
    data = json.loads(out)
    assert code == 1 and data["refused"] and data["space"] == "example-org/demo" and data["served"]
    first, second = data["bindings"]
    assert (first["station"], first["place"], first["verdict"], first["model_state"]) == (
        "developer", 1, "ok", "live",
    )  # fmt: skip
    assert second["verdict"] == "refused" and second["model_state"] == "live"
    assert "product-owner" in data["unstaffed"] and "engine" not in data["unstaffed"]


def test_json_with_no_host_file(repo: Path, prober: _Prober) -> None:
    code, out = _check("--json")
    assert code == 0 and json.loads(out)["found"] is False


@pytest.mark.usefixtures("repo")
def test_fresh_bypasses_the_probe_cache(tmp_path: Path, prober: _Prober) -> None:
    _host(tmp_path, GOOD)
    _check()
    _check()
    assert prober.asked == ["prov/live"]
    _check("--fresh")
    assert prober.asked == ["prov/live", "prov/live"]


@pytest.mark.usefixtures("repo")
def test_an_unprobed_model_is_never_ok_and_is_not_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bindings, "prober_for", lambda harness: None)
    _host(tmp_path, GOOD.replace("opencode", "claude-code").replace("prov/live", "claude-x"))
    code, out = _check()
    assert code == 0
    assert "— unprobed (model unprobed: claude-code has no probe)" in out and "— ok" not in out


@pytest.mark.usefixtures("prober")
def test_nothing_is_written_in_the_repo(repo: Path, tmp_path: Path) -> None:
    _host(tmp_path, GOOD)
    before = git(repo, "status", "--porcelain", "--ignored")
    _check()
    _check("--json")
    assert git(repo, "status", "--porcelain", "--ignored") == before


@pytest.mark.usefixtures("prober")
def test_it_runs_over_a_stale_artifact(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_migration_trigger import _old_root_plan

    _old_root_plan(repo)
    monkeypatch.delenv("FR_SKIP_MIGRATION")
    _host(tmp_path, GOOD)
    code, out = _check()
    assert code == 0, out
    assert "developer #1" in out


@pytest.mark.usefixtures("repo", "prober")
def test_without_fr_dispatch_every_runner_is_not_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import hosts_cmd

    real = hosts_cmd.importlib.util.find_spec
    monkeypatch.setattr(
        hosts_cmd.importlib.util,
        "find_spec",
        lambda name, *a: None if name == "fr_dispatch" else real(name, *a),
    )
    _host(tmp_path, GOOD)
    code, out = _check()
    assert code == 1 and "runner `herdr` is not installed" in out
    assert "uv tool install --with fr-dispatch fr" in out


@pytest.mark.usefixtures("repo")
def test_text_from_a_probe_is_printed_without_control_characters_or_markup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _Prober("unknown", "\x1b[31m[bold]red[/bold]\x07")
    monkeypatch.setattr(bindings, "prober_for", lambda harness: fake)
    _host(tmp_path, GOOD)
    code, out = _check()
    assert code == 0 and "\x1b" not in out and "\x07" not in out
    assert "\\x1b[31m[bold]red[/bold]\\x07" in out
