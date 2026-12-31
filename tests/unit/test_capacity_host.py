"""What the host says: its slot number and its samples (spec 2026-12-batch-host-capacity R5-R8)."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

import pytest
from fr.capacity.host import (
    SampleFailed,
    host_slots,
    read_container,
    read_load,
    read_memory,
    run_bounded,
)
from fr.capacity.model import CapacityError, Container, Unread

MEMINFO = """\
MemTotal:       16303428 kB
MemFree:          917444 kB
MemAvailable:    8151714 kB
Buffers:          312340 kB
"""


def _cpus(n: int | None):  # noqa: ANN202
    return lambda: n


@pytest.mark.parametrize(("cpus", "slots"), [(12, 6), (1, 1), (None, 1)])
def test_without_the_file_half_the_cpus(tmp_path: Path, cpus: int | None, slots: int) -> None:
    got = host_slots(tmp_path / "hosts.yaml", _cpus(cpus))
    assert got.count == slots
    assert "CPU" in got.source


def test_without_the_key_half_the_cpus(tmp_path: Path) -> None:
    path = tmp_path / "hosts.yaml"
    path.write_text("schema_version: 1\nbindings: {}\n")
    got = host_slots(path, _cpus(12))
    assert got.count == 6 and str(path) in got.source


def test_slots_with_other_keys_of_the_file(tmp_path: Path) -> None:
    path = tmp_path / "hosts.yaml"
    path.write_text("schema_version: 1\nslots: 3\nprofiles: [dev]\nspaces: [example-org/demo]\n")
    got = host_slots(path, _cpus(12))
    assert got.count == 3 and str(path) in got.source


@pytest.mark.parametrize(
    "text",
    [
        "slots: 0\n",
        "slots: true\n",
        'slots: "3"\n',
        "slots: 2.5\n",
        "slots: 2\nslots: 3\n",
        "- slots\n",
        "slots: [\n",
        "slots: 2\nseen: 2026-13-45\n",
        "slots: 2\nslot: 3\n",
    ],
)
def test_a_wrong_value_raises_naming_the_file(tmp_path: Path, text: str) -> None:
    path = tmp_path / "hosts.yaml"
    path.write_text(f"schema_version: 1\n{text}")
    with pytest.raises(CapacityError, match=str(path)):
        host_slots(path, _cpus(12))


def test_a_version_too_long_to_print_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "hosts.yaml"
    path.write_text(f"schema_version: 0x{'f' * 6000}\n")
    with pytest.raises(CapacityError):
        host_slots(path, _cpus(12))


def test_an_unreadable_file_raises_naming_it(tmp_path: Path) -> None:
    path = tmp_path / "hosts.yaml"
    path.mkdir()
    with pytest.raises(CapacityError, match=str(path)):
        host_slots(path, _cpus(12))


def test_xdg_config_home_is_honoured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "fr").mkdir()
    (tmp_path / "fr" / "hosts.yaml").write_text("schema_version: 1\nslots: 4\n")
    assert host_slots(cpus=_cpus(12)).count == 4


def test_load_per_cpu() -> None:
    assert read_load(lambda: (9.0, 6.0, 3.0), _cpus(4)) == 1.5


def test_load_with_zero_or_unknown_cpus_is_unreadable() -> None:
    for cpus in (0, None):
        got = read_load(lambda: (1.0, 1.0, 1.0), _cpus(cpus))
        assert isinstance(got, Unread) and "CPU" in got.reason


def test_load_that_cannot_be_read() -> None:
    def broken() -> tuple[float, float, float]:
        raise OSError("no loadavg")

    got = read_load(broken, _cpus(4))
    assert isinstance(got, Unread) and "no loadavg" in got.reason


def _no_run(argv: Sequence[str], timeout: float) -> str:
    raise AssertionError(f"ran {argv}")


def test_memory_from_proc_meminfo() -> None:
    got = read_memory("linux", lambda: MEMINFO, _no_run)
    assert got == pytest.approx(8151714 / 16303428)


def test_memory_from_proc_meminfo_without_the_keys() -> None:
    got = read_memory("linux", lambda: "MemTotal: 1 kB\n", _no_run)
    assert isinstance(got, Unread) and "MemAvailable" in got.reason


def test_memory_from_sysctl() -> None:
    answers = {"kern.memorystatus_level": "37\n", "hw.memsize": "68719476736\n"}
    asked: list[tuple[Sequence[str], float]] = []

    def run(argv: Sequence[str], timeout: float) -> str:
        asked.append((argv, timeout))
        return answers[argv[-1]]

    assert read_memory("darwin", lambda: "", run) == pytest.approx(0.37)
    assert {a[0][0] for a in asked} == {"sysctl"} and {a[1] for a in asked} == {3}


@pytest.mark.parametrize(
    "answers",
    [
        {"kern.memorystatus_level": "lots\n", "hw.memsize": "68719476736\n"},
        {"kern.memorystatus_level": "37\n", "hw.memsize": "0\n"},
    ],
)
def test_memory_from_sysctl_that_does_not_parse(answers: dict[str, str]) -> None:
    got = read_memory("darwin", lambda: "", lambda argv, timeout: answers[argv[-1]])
    assert isinstance(got, Unread) and "sysctl" in got.reason


def test_a_failing_tool_is_an_unread_sample() -> None:
    def run(argv: Sequence[str], timeout: float) -> str:
        raise SampleFailed("sysctl is not installed")

    got = read_memory("darwin", lambda: "", run)
    assert got == Unread(reason="sysctl is not installed")
    got = read_container(run)
    assert got == Unread(reason="sysctl is not installed")


def test_the_container_sample() -> None:
    asked: list[float] = []

    def run(argv: Sequence[str], timeout: float) -> str:
        asked.append(timeout)
        assert argv[:2] == ["docker", "info"]
        return "2 2055487488\n"

    assert read_container(run) == Container(cpus=2, memory=2055487488)
    assert asked == [10]


@pytest.mark.parametrize("out", ["", "two 2055487488", "0 2055487488", "2"])
def test_a_container_answer_that_does_not_parse(out: str) -> None:
    got = read_container(lambda argv, timeout: out)
    assert isinstance(got, Unread) and "docker" in got.reason


def test_a_docker_that_exits_0_without_a_daemon_gives_its_own_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docker = tmp_path / "docker"
    docker.write_text("#!/bin/sh\necho '0 0'\necho 'permission denied on docker.sock' >&2\n")
    docker.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    got = read_container()
    assert isinstance(got, Unread) and "permission denied on docker.sock" in got.reason


def test_run_bounded_turns_every_failure_into_a_reason(tmp_path: Path) -> None:
    with pytest.raises(SampleFailed, match="not installed"):
        run_bounded([str(tmp_path / "no-such-tool")], 3)
    with pytest.raises(SampleFailed, match="exited 3"):
        run_bounded([sys.executable, "-c", "import sys; sys.exit(3)"], 3)
    with pytest.raises(SampleFailed, match="within"):
        run_bounded([sys.executable, "-c", "import time; time.sleep(5)"], 0.3)
    assert run_bounded([sys.executable, "-c", "import os; print(os.environ['LC_ALL'])"], 5) == "C\n"


def test_output_that_is_not_utf8_is_an_unread_sample() -> None:
    def run(argv: object, timeout: float) -> str:
        return run_bounded(
            [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'2 \\xff')"], 5
        )

    assert isinstance(read_container(run), Unread)


def test_a_sample_never_reads_frs_own_stdin(monkeypatch: pytest.MonkeyPatch) -> None:
    """p1-r27: ps, sysctl and docker info start with their stdin closed to fr's."""
    import subprocess

    from fr.capacity import host

    seen: list[object] = []
    real = subprocess.run

    def run(*args: object, **kw: object) -> object:
        seen.append(kw.get("stdin"))
        return real(*args, **kw)  # type: ignore[call-overload]

    monkeypatch.setattr(host.subprocess, "run", run)
    run_bounded([sys.executable, "-c", "pass"], 5)
    assert seen == [subprocess.DEVNULL]
