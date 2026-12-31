"""What a command line asks for, and the line that fits a grant (spec
2026-12-batch-compute-admission R4). Pure: the host's CPU count is passed in."""

from __future__ import annotations

import shlex

import pytest
from fr.capacity.parallel import TOOL_VARIABLES, asked, fit

CPUS = 12

# (line, env, granted) -> (asked, lowerable, fitted line, MAKEFLAGS after or None)
CASES: list[tuple[str, dict[str, str], int, int, bool, str, str | None]] = [
    ("pytest -n 8 tests", {}, 5, 8, True, "pytest -n 5 tests", None),
    ("pytest -n8 tests", {}, 5, 8, True, "pytest -n5 tests", None),
    ("pytest -n=8 tests", {}, 5, 8, True, "pytest -n=5 tests", None),
    ("pytest --numprocesses 8", {}, 5, 8, True, "pytest --numprocesses 5", None),
    ("pytest --numprocesses=8", {}, 5, 8, True, "pytest --numprocesses=5", None),
    ("pytest -n auto", {}, 5, CPUS, True, "pytest -n 5", None),
    ("pytest -n logical -q", {}, 5, CPUS, True, "pytest -n 5 -q", None),
    ("pytest -nauto", {}, 5, CPUS, True, "pytest -n5", None),
    ("pytest -q", {}, 1, 1, True, "pytest -q", None),
    ("pytest -n 0", {}, 1, 1, True, "pytest -n 0", None),
    ("pytest -n 2", {}, 5, 2, True, "pytest -n 2", None),  # a count under the grant stays
    ("pytest -n 4 -n 8", {}, 5, 8, True, "pytest -n 4 -n 5", None),  # the last one counts
    ("make -j8", {}, 4, 8, True, "make -j4", None),
    ("gmake -j 8 all", {}, 4, 8, True, "gmake -j 4 all", None),
    ("make --jobs=8", {}, 4, 8, True, "make --jobs=4", None),
    ("make -j all", {}, 4, CPUS, True, "make -j4 all", None),
    ("make -j", {}, 4, CPUS, True, "make -j4", None),
    ("make all", {}, 1, 1, True, "make all", None),
    ("make all", {"MAKEFLAGS": "-j8"}, 4, 8, True, "make all", "-j4"),
    ("make all", {"MAKEFLAGS": "-k -j"}, 4, CPUS, True, "make all", "-k -j4"),
    ("make -j2 all", {"MAKEFLAGS": "-j8"}, 4, 2, True, "make -j2 all", "-j8"),
    (
        "make all",
        {"MAKEFLAGS": " -j8 --jobserver-auth=fifo:/tmp/x"},
        4,
        1,
        True,
        "make all",
        " -j8 --jobserver-auth=fifo:/tmp/x",
    ),
    ("ninja -j 8", {}, 4, 8, True, "ninja -j 4", None),
    ("ninja -C build", {}, 4, CPUS, True, "ninja -j4 -C build", None),
    ("cargo build -j 8", {}, 4, 8, True, "cargo build -j 4", None),
    ("cargo build --jobs=8", {}, 4, 8, True, "cargo build --jobs=4", None),
    ("cargo build", {}, 4, CPUS, True, "cargo build", None),
    ("cargo test -- -j 8", {}, 4, CPUS, True, "cargo test -- -j 8", None),
    # behind the prefixes
    ("uv run pytest -n 8", {}, 5, 8, True, "uv run pytest -n 5", None),
    ("uv run --with x pytest -n 8", {}, 5, 8, True, "uv run --with x pytest -n 5", None),
    ("uv run --with=x -q pytest -n 8", {}, 5, 8, True, "uv run --with=x -q pytest -n 5", None),
    ("uv run -m pytest -n 8", {}, 5, 8, True, "uv run -m pytest -n 5", None),
    ("python -m pytest -n 8", {}, 5, 8, True, "python -m pytest -n 5", None),
    ("python3.12 -X dev -m pytest -n 8", {}, 5, 8, True, "python3.12 -X dev -m pytest -n 5", None),
    ("env A=b pytest -n 8", {}, 5, 8, True, "env A=b pytest -n 5", None),
    ("env -u X A=b make -j8", {}, 4, 8, True, "env -u X A=b make -j4", None),
    ("A=b env pytest -n 8", {}, 5, 8, True, "A=b env pytest -n 5", None),
    ("nice -n 5 make -j8", {}, 4, 8, True, "nice -n 5 make -j4", None),
    ("nice -5 ninja", {}, 4, CPUS, True, "nice -5 ninja -j4", None),
    ("fr isolation exec -- pytest -n 8", {}, 5, 8, True, "fr isolation exec -- pytest -n 5", None),
    (
        "uv run fr isolation exec --branch b -- uv run pytest -n auto",
        {},
        5,
        CPUS,
        True,
        "uv run fr isolation exec --branch b -- uv run pytest -n 5",
        None,
    ),
    (
        "fr hosts run --cpus 2 -- make -j8",
        {},
        4,
        8,
        True,
        "fr hosts run --cpus 2 -- make -j4",
        None,
    ),
    # {cpus}
    ("mytool --threads {cpus} --x={cpus}", {}, 3, 1, True, "mytool --threads 3 --x=3", None),
    # left alone
    ("grep pytest -n 4 file", {}, 3, 1, False, "grep pytest -n 4 file", None),
    ("cp make -j8", {}, 3, 1, False, "cp make -j8", None),
    ("sh -c 'pytest -n 8'", {}, 3, 1, False, "sh -c 'pytest -n 8'", None),
    ("python script.py -n 8", {}, 3, 1, False, "python script.py -n 8", None),
    ("pytest -n many", {}, 3, 1, True, "pytest -n many", None),
]


@pytest.mark.parametrize(("line", "env", "granted", "count", "lowerable", "fitted", "flags"), CASES)
def test_a_line_asks_and_is_fitted(
    line: str,
    env: dict[str, str],
    granted: int,
    count: int,
    lowerable: bool,
    fitted: str,
    flags: str | None,
) -> None:
    argv = shlex.split(line)
    got = asked(argv, env, CPUS)
    assert (got.count, got.lowerable) == (count, lowerable)
    after = fit(argv, env, granted)
    assert shlex.join(after.argv) == shlex.join(shlex.split(fitted))
    assert after.env.get("MAKEFLAGS") == flags
    if after.argv != argv or after.env.get("MAKEFLAGS") != env.get("MAKEFLAGS"):
        assert after.lowered, "what was lowered is said"


@pytest.mark.parametrize(
    ("line", "command", "tool", "workers"),
    [
        ("uv run pytest -n 8", "uv (pytest)", "pytest", 8),
        ("pytest -n auto", "pytest", "pytest", None),
        ("pytest", "pytest", "pytest", 1),
        ("/usr/bin/make -j4 all", "make", "make", 4),
        ("ninja", "ninja", "ninja", None),
        ("python -m pytest -n 3", "python (pytest)", "pytest", 3),
        ("mytool {cpus}", "mytool", None, None),
        ("./build.sh --secret=hunter2", "build.sh", None, 1),
    ],
)
def test_the_command_is_its_program_and_tool_never_its_arguments(
    line: str, command: str, tool: str | None, workers: int | None
) -> None:
    got = asked(shlex.split(line), {}, CPUS)
    assert (got.command, got.tool, got.workers) == (command, tool, workers)


def test_an_unknown_cpu_count_makes_every_cpu_one() -> None:
    assert asked(["ninja"], {}, None).count == 1


def test_the_variables_carry_the_grant_never_above_a_lower_value_of_the_caller() -> None:
    env = {
        "PYTEST_XDIST_AUTO_NUM_WORKERS": "2",
        "CARGO_BUILD_JOBS": "auto",
        "UV_CONCURRENT_BUILDS": "16",
        "GOMAXPROCS": "0",
        "FR_COMPUTE_CPUS": "1",
        "PATH": "/bin",
    }
    after = fit(["true"], env, 4).env
    assert after["FR_COMPUTE_CPUS"] == "4"
    assert after["PYTEST_XDIST_AUTO_NUM_WORKERS"] == "2"
    assert after["CARGO_BUILD_JOBS"] == "4"
    assert after["UV_CONCURRENT_BUILDS"] == "4"
    assert after["GOMAXPROCS"] == "4"
    assert after["PATH"] == "/bin"
    assert env["GOMAXPROCS"] == "0", "the caller's mapping is left as it is"
    assert set(TOOL_VARIABLES) >= {
        "FR_COMPUTE_CPUS",
        "PYTEST_XDIST_AUTO_NUM_WORKERS",
        "CARGO_BUILD_JOBS",
        "UV_CONCURRENT_BUILDS",
        "GOMAXPROCS",
    }
    assert set(fit(["true"], {}, 3).env) == set(TOOL_VARIABLES)
