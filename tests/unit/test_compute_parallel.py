"""What a command line asks for, and the line that fits a grant (spec
2026-12-batch-compute-admission R4). Pure: the host's CPU count is passed in."""

from __future__ import annotations

import shlex

import pytest
from fr.capacity.parallel import TOOL_VARIABLES, asked, fit, program, undeclared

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
    ("env - A=b pytest -n 8", {}, 5, 8, True, "env - A=b pytest -n 5", None),
    ("env -i A=b pytest -n 8", {}, 5, 8, True, "env -i A=b pytest -n 5", None),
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
        "fr hosts run --cpus 2 -- make -j8",  # p1-r29: the inner run fits its own
        None,
    ),
    (
        "fr hosts run --cpus 8 -- tool -j {cpus}",
        {},
        2,
        1,
        True,
        "fr hosts run --cpus 8 -- tool -j {cpus}",
        None,
    ),
    (  # the inner run's own options are the outer one's to fill in, its command is not
        "fr hosts run --cpus {cpus} -- tool -j {cpus}",
        {},
        2,
        1,
        True,
        "fr hosts run --cpus 2 -- tool -j {cpus}",
        None,
    ),
    (  # p1-r30: in a container the inner run cannot see the outer grant
        "fr isolation exec -- fr hosts run -- pytest -n 8",
        {},
        2,
        8,
        True,
        "fr isolation exec -- fr hosts run -- pytest -n 2",
        None,
    ),
    (
        "uv run fr isolation exec --branch b -- fr hosts run -- make -j8",
        {},
        2,
        8,
        True,
        "uv run fr isolation exec --branch b -- fr hosts run -- make -j2",
        None,
    ),
    (  # the inner run is on the host here, and is the one that enters the container
        "fr hosts run --container -- fr isolation exec -- pytest -n 8",
        {},
        2,
        8,
        True,
        "fr hosts run --container -- fr isolation exec -- pytest -n 8",
        None,
    ),
    ("fr hosts run -- pytest -n 4", {}, 2, 4, True, "fr hosts run -- pytest -n 4", None),
    ("fr hosts run -- make -j{cpus}", {}, 2, CPUS, True, "fr hosts run -- make -j{cpus}", None),
    # {cpus}
    ("mytool --threads {cpus} --x={cpus}", {}, 3, 1, True, "mytool --threads 3 --x=3", None),
    # left alone
    ("grep pytest -n 4 file", {}, 3, 1, False, "grep pytest -n 4 file", None),
    ("cp make -j8", {}, 3, 1, False, "cp make -j8", None),
    ("sh -c 'pytest -n 8'", {}, 3, 1, False, "sh -c 'pytest -n 8'", None),
    ("python script.py -n 8", {}, 3, 1, False, "python script.py -n 8", None),
    ("pytest -n many", {}, 3, 1, True, "pytest -n many", None),
    # p1-r8: a count in its own word after --jobs, -j {cpus}, MAKEFLAGS "-j N"
    ("make --jobs 2 all", {}, 5, 2, True, "make --jobs 2 all", None),
    ("make --jobs 8 all", {}, 5, 8, True, "make --jobs 5 all", None),
    ("make -j {cpus} all", {}, 2, CPUS, True, "make -j 2 all", None),
    ("make --jobs={cpus} all", {}, 2, CPUS, True, "make --jobs=2 all", None),
    ("make all", {"MAKEFLAGS": "-j 2"}, 5, 2, True, "make all", "-j 2"),
    ("make all", {"MAKEFLAGS": "-k -j 8"}, 5, 8, True, "make all", "-k -j5"),
    # p1-r10: clustered short flags, ninja's 0, MAKEFLAGS on the line, uv's own options
    ("make -kj8 all", {}, 4, 8, True, "make -kj4 all", None),
    ("make -sj", {}, 4, CPUS, True, "make -sj4", None),
    ("gmake -ksj 8", {}, 4, 8, True, "gmake -ksj 4", None),
    ("pytest -xn8", {}, 5, 8, True, "pytest -xn5", None),
    ("pytest -xn 8", {}, 5, 8, True, "pytest -xn 5", None),
    ("pytest -xnauto", {}, 5, CPUS, True, "pytest -xn5", None),
    ("ninja -j0", {}, 4, CPUS, True, "ninja -j4", None),
    ("ninja -vj8", {}, 4, 8, True, "ninja -vj4", None),
    ("cargo build -vj8", {}, 4, 8, True, "cargo build -vj4", None),
    ("env MAKEFLAGS=-j8 make", {}, 4, 8, True, "env MAKEFLAGS=-j4 make", None),
    ("MAKEFLAGS=-j8 make all", {"MAKEFLAGS": "-j2"}, 4, 8, True, "MAKEFLAGS=-j4 make all", "-j2"),
    ("uv -q run pytest -n 8", {}, 5, 8, True, "uv -q run pytest -n 5", None),
    ("uv --directory x run pytest -n 8", {}, 5, 8, True, "uv --directory x run pytest -n 5", None),
    ("uv run -w x pytest -n 8", {}, 5, 8, True, "uv run -w x pytest -n 5", None),
    ("uv run -i https://i pytest -n 8", {}, 5, 8, True, "uv run -i https://i pytest -n 5", None),
    ("uv run --no-extra x pytest -n 8", {}, 5, 8, True, "uv run --no-extra x pytest -n 5", None),
    (
        "uv run --upgrade-group g pytest -n 8",
        {},
        5,
        8,
        True,
        "uv run --upgrade-group g pytest -n 5",
        None,
    ),
    # a spelling fr cannot read for sure is left as it is
    ("make -Cj8", {}, 4, 1, True, "make -Cj8", None),
    ("pytest -kn8", {}, 3, 1, True, "pytest -kn8", None),
    ("make -kjx", {}, 3, 1, True, "make -kjx", None),
    # p1-r11: pytest refuses workers under --pdb: auto stays, one CPU is asked
    ("pytest --pdb -n auto", {}, 5, 1, True, "pytest --pdb -n auto", None),
    # p1-r23: {cpus} as the separate value of every count flag
    ("make --jobs {cpus} all", {}, 2, CPUS, True, "make --jobs 2 all", None),
    ("cargo build --jobs {cpus}", {}, 2, CPUS, True, "cargo build --jobs 2", None),
    ("pytest --numprocesses {cpus}", {}, 2, CPUS, True, "pytest --numprocesses 2", None),
    ("ninja -j {cpus}", {}, 2, CPUS, True, "ninja -j 2", None),
    ("MAKEFLAGS='-j {cpus}' make", {}, 2, CPUS, True, "MAKEFLAGS=-j2 make", None),
    # p1-r24: a count a tool that takes every CPU by itself gives fr cannot read: every CPU
    ("cargo build -j default", {}, 4, CPUS, True, "cargo build -j default", None),
    ("cargo build -j -2", {}, 4, CPUS, True, "cargo build -j -2", None),
    ("cargo build --jobs=-2", {}, 4, CPUS, True, "cargo build --jobs=-2", None),
    ("cargo build --jobs -2", {}, 4, CPUS, True, "cargo build --jobs -2", None),
    ("ninja -j x", {}, 4, CPUS, True, "ninja -j x", None),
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
        # p1-r7: wrapped again, the inner command's workers are its own, not the outer's
        ("fr hosts run -- pytest -n 4", "fr (pytest)", "pytest", 1),
        # on a host worktree the inner run does see the outer grant, and may take all of it
        ("fr isolation exec -- fr hosts run -- pytest -n 4", "fr (pytest)", "pytest", 1),
        ("fr hosts run --cpus 4 -- fr hosts run -- pytest -n 4", "fr (pytest)", "pytest", 1),
        ("fr isolation exec -- make -j4", "fr (make)", "make", 4),
        # p1-r25: a tool fr does not know, wrapped, has one worker of its own
        ("fr hosts run -- tool -j {cpus}", "fr", None, 1),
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


# -- a program whose workers fr does not read (spec 2027-01-batch-custom-compute-budget R1, R2) --

R1_LINE = (
    "1 CPU is reserved for node. If it works in parallel, stop it and declare that: "
    "`fr hosts run --cpus MIN-MAX -- …`, with `{cpus}` where it takes its worker count"
)


def _note(line: str, cpus: tuple[int, int | None] | None, granted: int) -> str | None:
    argv = shlex.split(line)
    return undeclared(argv, asked(argv, {}, CPUS), cpus, granted)


@pytest.mark.parametrize(
    "line",
    [
        "node sweep.cjs",
        "node sweep.cjs pages 6",  # a number on the line is no worker count
        "node sweep.cjs --workers=6 -j 6 -n 6",
        "/usr/local/bin/node sweep.cjs",
        "uv run node sweep.cjs",
        "fr isolation exec -- node sweep.cjs",
        "env A=1 nice -n 5 node sweep.cjs",
        "node sweep.cjs pages {cpus}",  # `{cpus}` without `--cpus` is still 1
    ],
)
def test_a_program_fr_does_not_know_without_cpus_is_told_how_to_declare(line: str) -> None:
    assert _note(line, None, 1) == R1_LINE


def test_a_range_granted_in_part_without_cpus_on_the_line_says_nothing_follows_it() -> None:
    note = _note("node sweep.cjs pages 6", (6, 1), 4)
    assert note is not None
    assert note.startswith("node was granted 4 of the 6 CPUs asked")
    assert "FR_COMPUTE_CPUS" in note and "`{cpus}`" in note


@pytest.mark.parametrize(
    ("line", "cpus", "granted"),
    [
        ("pytest -n 8", None, 1),
        ("make -j4", None, 1),
        ("ninja", None, 1),
        ("cargo build", None, 1),
        ("uv run pytest", None, 1),
        ("python -m pytest -n 3", (6, 1), 3),
        ("node sweep.cjs pages 6", (6, None), 5),  # `--cpus N`: a fixed count, waited for whole
        ("node sweep.cjs pages 6", (6, 1), 6),  # a range granted whole
        ("node sweep.cjs pages {cpus}", (6, 1), 4),  # the line follows the grant
        ("node sweep.cjs --pages={cpus}", (6, 1), 4),
        # the inner `fr hosts run` speaks for its own command
        ("fr hosts run -- node sweep.cjs", None, 1),
        ("fr hosts run --cpus 1-6 -- node sweep.cjs", (6, 1), 2),
        ("fr isolation exec -- fr hosts run -- node sweep.cjs", None, 1),
    ],
)
def test_a_known_tool_a_fixed_count_a_whole_grant_or_an_inner_run_gets_no_line(
    line: str, cpus: tuple[int, int | None] | None, granted: int
) -> None:
    assert _note(line, cpus, granted) is None


@pytest.mark.parametrize(
    "line", ["env -i pytest -n 8", "env -iuHOME pytest -n 8", "env -iu HOME pytest -n 8"]
)
def test_env_with_clustered_options_is_read_only_when_its_command_is_sure(line: str) -> None:
    """l-security-r1: a value joined to its cluster hides nothing, so that line is still read."""
    argv = shlex.split(line)
    sure = "-iu " not in line
    said = asked(argv, {}, CPUS)
    assert (said.tool, said.count) == (("pytest", 8) if sure else (None, 1))
    assert fit(argv, {}, 3).argv[-1] == ("3" if sure else "8")


@pytest.mark.parametrize(
    ("line", "name"),
    [
        ("gmake -j4", "gmake (make)"),
        ("uv run pytest -n 4", "pytest"),
        ("python -m pytest", "pytest"),
        ("py.test", "py.test (pytest)"),
    ],
)
def test_a_known_tool_is_named_with_the_program_it_was_started_as(line: str, name: str) -> None:
    """The name the helper's warning carries (R10)."""
    argv = shlex.split(line)
    assert program(argv, asked(argv, {}, CPUS)) == name


@pytest.mark.parametrize("cpus", [None, (6, 1)])
@pytest.mark.parametrize(
    ("line", "program", "secrets"),
    [
        (
            "/home/me/secret-dir/sweep --token=hunter2 /srv/private/pages 6",
            "sweep",
            ("hunter2", "token", "/home/me", "secret-dir", "/srv/private", "pages"),
        ),
        # review p1-r1: env takes any word with `=` as an assignment, not only a NAME=value
        (
            "env 'npm_config_//registry.npmjs.org/:_authToken=S3CRET' npm run sweep",
            "npm",
            ("S3CRET", "_authToken", "registry"),
        ),
        ("env -i MY-TOKEN=abc node x", "node", ("MY-TOKEN", "abc")),
        # l-security-r1: in a cluster these options take the next word as alone
        ("env -iS 'node sweep.cjs --token hunter2'", "env", ("sweep", "token", "hunter2")),
        ("env -iS'node sweep.cjs --token hunter2'", "env", ("sweep", "token", "hunter2")),
        ("env -iu GH_TOKEN node x", "env", ("GH_TOKEN",)),
        ("env -0iC /srv/private node x", "env", ("srv", "private")),
        ("env -vP /srv/private node x", "env", ("srv", "private")),
        # a program that is a URL: its query and fragment are never printed
        (
            "uv run 'https://raw.githubusercontent.com/o/r/main/sweep.py?token=T#frag'",
            "uv",
            ("token", "?", "#frag", "githubusercontent"),
        ),
    ],
)
def test_the_line_names_the_program_and_nothing_else_of_the_command(
    cpus: tuple[int, int | None] | None, line: str, program: str, secrets: tuple[str, ...]
) -> None:
    note = _note(line, cpus, 1)
    assert note is not None
    assert f"reserved for {program}." in note or note.startswith(f"{program} was granted")
    for word in secrets:
        assert word not in note
