"""The two declarations and `reach:` (spec 2026-12-batch-station-bindings R1, R4, R8): what
each file accepts, and every refusal naming the file and the field."""

from __future__ import annotations

import pytest
from fr.stations.model import StationsError, parse_host, parse_stations
from fr.stations.reach import profiles_problem, reach_problem

STATIONS = "stations.yaml"
HOST = "hosts.yaml"

GOOD_STATIONS = """\
schema_version: 1
stations:
  developer:
    requires: [git, tests, scm]
    profile: dev
    limit: 2
  ops: {}
"""

GOOD_HOST = """\
schema_version: 1
spaces: [example-org/demo, example-org/track@main]
profiles: [dev]
slots: 4
bindings:
  developer:
    - {runner: herdr, harness: claude-code, model: claude-sonnet-5}
    - runner: herdr-core
      harness: opencode
      model: prov/std
      provides: [git, tests]
      spaces: [example-org/demo]
"""


def test_a_stations_file_of_the_specs_shape_parses() -> None:
    parsed = parse_stations(GOOD_STATIONS, STATIONS)
    dev = parsed.stations["developer"]
    assert dev.requires == ("git", "tests", "scm") and dev.profile == "dev" and dev.limit == 2
    assert parsed.stations["ops"].requires == () and parsed.stations["ops"].limit is None


def test_a_host_file_of_the_specs_shape_parses() -> None:
    host = parse_host(GOOD_HOST.encode(), HOST)
    first, fallback = host.bindings["developer"]
    assert (first.runner, first.harness, first.provides, first.spaces) == (
        "herdr", "claude-code", None, None,
    )  # fmt: skip
    assert fallback.provides == ("git", "tests") and fallback.spaces == ("example-org/demo",)
    assert host.slots == 4 and host.profiles == ("dev",)


def _stations_error(text: str) -> str:
    with pytest.raises(StationsError) as err:
        parse_stations(text, STATIONS)
    assert str(err.value).startswith(f"{STATIONS}: "), err.value
    return str(err.value)


def _host_error(text: str) -> str:
    with pytest.raises(StationsError) as err:
        parse_host(text, HOST)
    assert str(err.value).startswith(f"{HOST}: "), err.value
    return str(err.value)


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ("stations:\n  developer: {needs: [git]}\n", "stations.developer.needs"),
        ("stations:\n  developer: {requires: [gpu]}\n", "stations.developer.requires#1"),
        ("stations:\n  Developer: {}\n", "stations.Developer"),
        ("stations:\n  developer: {limit: 0}\n", "stations.developer.limit"),
        ("stations:\n  developer: {limit: true}\n", "stations.developer.limit"),
        ("stations:\n  developer: {profile: '-x'}\n", "stations.developer.profile"),
        ("stations: [developer]\n", "stations"),
        ("colour: blue\n", "colour"),
    ],
    ids=[
        "unknown-key", "unknown-capability", "bad-name", "limit-0", "limit-bool",
        "bad-profile", "not-a-mapping", "unknown-top-key",
    ],
)  # fmt: skip
def test_a_malformed_stations_file_names_the_field(body: str, field: str) -> None:
    assert f"`{field}`" in _stations_error("schema_version: 1\n" + body)


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ("bindings:\n  developer:\n    - {runner: herdr, harness: claude, model: m}\n",
         "bindings.developer#1.harness"),
        ("bindings:\n  developer:\n    - {runner: herdr, harness: omp, model: -rm}\n",
         "bindings.developer#1.model"),
        ("bindings:\n  developer:\n    - {runner: herdr, harness: omp, model: m,"
         " provides: [gpu]}\n", "bindings.developer#1.provides#1"),
        ("bindings:\n  developer:\n    - {runner: herdr, harness: omp, model: m, gpu: 1}\n",
         "bindings.developer#1.gpu"),
        ("bindings:\n  developer:\n    - {runner: herdr, harness: omp, model: m, spaces: []}\n",
         "bindings.developer#1.spaces"),
        ("bindings:\n  developer: []\n", "bindings.developer"),
        ("slots: 0\n", "slots"),
        ("spaces: [example-org]\n", "spaces#1"),
        ("spaces: ['example-org/demo@-x']\n", "spaces#1"),
        ("profiles: ['a b']\n", "profiles#1"),
    ],
    ids=[
        "bad-harness", "dash-model", "unknown-provides", "unknown-binding-key",
        "no-binding-spaces", "empty-bindings", "slots-0", "space-no-repo", "space-dash-branch",
        "bad-profile",
    ],
)  # fmt: skip
def test_a_malformed_host_file_names_the_field(body: str, field: str) -> None:
    assert f"`{field}`" in _host_error("schema_version: 1\n" + body)


def test_a_binding_space_the_host_does_not_list_is_refused() -> None:
    text = (
        "schema_version: 1\nspaces: [example-org/demo]\nbindings:\n  developer:\n"
        "    - {runner: herdr, harness: omp, model: m, spaces: [example-org/other]}\n"
    )
    why = _host_error(text)
    assert "`bindings.developer#1.spaces`" in why and "example-org/other" in why


@pytest.mark.parametrize(
    "space",
    ["example-org/.github", "example-org/demo@feat+x", "example-org/demo@feat/x", "group/sub/demo"],
)
def test_a_space_a_forge_and_git_allow_is_accepted(space: str) -> None:
    assert parse_host(f"schema_version: 1\nspaces: ['{space}']\n", HOST).spaces == (space,)


@pytest.mark.parametrize(
    "space", ["example-org/..", "example-org/demo@", "example-org/demo@x/", "example-org/demo@a..b"]
)
def test_a_space_no_forge_or_git_allows_is_refused(space: str) -> None:
    assert "`spaces#1`" in _host_error(f"schema_version: 1\nspaces: ['{space}']\n")


def test_a_binding_space_matches_the_hosts_whatever_the_case_of_its_repo() -> None:
    text = (
        "schema_version: 1\nspaces: [Example-Org/Demo]\nbindings:\n  developer:\n"
        "    - {runner: herdr, harness: omp, model: m, spaces: [example-org/demo]}\n"
    )
    assert parse_host(text, HOST).bindings["developer"][0].spaces == ("example-org/demo",)


@pytest.mark.parametrize(
    ("key", "said"), [("1", "`1` in `stations`"), ("on", "`True` in `stations`")]
)
def test_a_key_that_is_not_text_is_named_as_it_reads(key: str, said: str) -> None:
    why = _stations_error(f"schema_version: 1\nstations:\n  {key}: {{}}\n")
    assert said in why and "quote it" in why


@pytest.mark.parametrize(
    "value", ["2026-13-45", "!!int x", "!!timestamp foo", "!!bool x", "[" * 3000 + "]" * 3000]
)
def test_a_value_yaml_cannot_build_is_a_named_error(value: str) -> None:
    assert "not valid YAML" in _stations_error(f"schema_version: 1\nstations: {value}\n")


@pytest.mark.parametrize(
    "stations", ["&a\n  x: *a", "{x: {requires: &a [*a]}}"], ids=["mapping", "list"]
)
def test_an_alias_inside_its_own_anchor_is_a_named_error(stations: str) -> None:
    assert "`stations.x" in _stations_error(f"schema_version: 1\nstations: {stations}\n")


@pytest.mark.parametrize("key", ["stations", "schema_version"])
def test_nested_aliases_do_not_multiply_the_work(key: str) -> None:
    """Forty levels of nine spell out to 9**40 items; read once each, they are forty lists."""
    levels = ["a0: &a0 [x, x, x, x, x, x, x, x, x]"]
    levels += [f"a{n}: &a{n} [{', '.join([f'*a{n - 1}'] * 9)}]" for n in range(1, 40)]
    head = "" if key == "schema_version" else "schema_version: 1\n"
    assert _stations_error(f"{head}{'\n'.join(levels)}\n{key}: *a39\n")


def test_a_profile_block_that_hides_its_reach_is_named() -> None:
    assert profiles_problem(None) is None and profiles_problem({"dev": None, "ops": {}}) is None
    assert "`profiles:` must be a mapping" in (profiles_problem([{"dev": {}}]) or "")
    assert "profile `dev` must be a mapping" in (profiles_problem({"dev": "x"}) or "")


def test_every_problem_of_a_file_is_named_at_once() -> None:
    why = _stations_error("schema_version: 1\nstations:\n  a: {limit: 0, profile: '-x'}\n")
    assert "`stations.a.limit`" in why and "`stations.a.profile`" in why


@pytest.mark.parametrize("parse", [parse_stations, parse_host])
@pytest.mark.parametrize(
    ("text", "needle"),
    [
        ("stations: {}\n", "`schema_version`: missing"),
        ("schema_version: 2\n", "newer than this fr reads"),
        ("schema_version: '1'\n", "must be 1"),
        ("- 1\n", "must be a mapping"),
        ("schema_version: 1\nschema_version: 1\n", "repeated key `schema_version`"),
        ("schema_version: [1\n", "not valid YAML"),
        (b"schema_version: 1\n# \xff\xfe\n", "not UTF-8"),
    ],
    ids=["missing-version", "future-version", "string-version", "not-a-mapping",
         "repeated-key", "invalid-yaml", "undecodable"],
)  # fmt: skip
def test_a_file_fr_cannot_read_names_the_file(
    parse: object, text: str | bytes, needle: str
) -> None:
    with pytest.raises(StationsError) as err:
        parse(text, "the-file.yaml")  # type: ignore[operator]
    assert str(err.value).startswith("the-file.yaml: ") and needle in str(err.value)


@pytest.mark.parametrize(
    ("station", "said"),
    [
        ("{limit: 1, limit: 2}", "line 4: repeated key `limit`"),
        ("{profile: 2026-13-45}", "line 4: a value cannot be read"),
        ("{limit: [}", "line 4: "),
    ],
    ids=["repeated", "unreadable", "syntax"],
)
def test_a_yaml_refusal_names_its_line(station: str, said: str) -> None:
    why = _stations_error(f"schema_version: 1\nstations:\n  a: {{}}\n  b: {station}\n")
    assert said in why and "\n" not in why


def test_a_repeated_station_is_refused() -> None:
    why = _stations_error("schema_version: 1\nstations:\n  a: {}\n  a: {}\n")
    assert "repeated key `a`" in why


# --- reach: (R8) -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "reach",
    [
        [],
        ["api.example.com:443", "localhost:1", "10.0.0.1:65535", "[::1]:8080", "[2001:db8::1]:22"],
    ],
    ids=["empty", "every-form"],
)
def test_a_well_formed_reach_passes(reach: list[str]) -> None:
    assert reach_problem({"purpose": "x", "reach": reach}) is None


def test_a_profile_without_reach_passes() -> None:
    assert reach_problem({"purpose": "x"}) is None
    assert reach_problem("not a mapping") is None


@pytest.mark.parametrize(
    "entry",
    [
        "https://api.example.com:443",
        "api.example.com:443/path",
        "*.example.com:443",
        "api.example.com",
        "api.example.com:0",
        "api.example.com:65536",
        "256.1.1.1:80",
        "[::1]",
        "[nope]:80",
        "[::1%*]:22",
        "[fe80::1%eth0]:22",
        "::1:80",
        42,
    ],
)
def test_a_malformed_reach_entry_is_named(entry: object) -> None:
    why = reach_problem({"reach": ["ok.example.com:443", entry]})
    assert why is not None and repr(entry) in why, why


def test_a_reach_that_is_not_a_list_is_refused() -> None:
    why = reach_problem({"reach": "api.example.com:443"})
    assert why is not None and "must be a list" in why
