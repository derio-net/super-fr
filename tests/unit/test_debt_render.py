from __future__ import annotations

import pytest
from fr.debt.model import SourceStatus
from fr.debt.render import source_category


def test_oversize_bodies_and_payloads_yield_no_figures() -> None:
    import base64
    import json

    from fr.debt.render import FIGURES_PREFIX, parse_figures

    def block(raw: bytes) -> str:
        return f"{FIGURES_PREFIX}{base64.b64encode(raw).decode()} -->"

    ok = block(json.dumps({"owed": 1, "acceptance": {"ci": 2}}).encode())
    assert parse_figures(ok) == {"owed": 1, "acceptance": {"ci": 2}}
    assert parse_figures(ok + " " * 70000) is None  # body past 64 KiB
    assert (
        parse_figures(block(json.dumps({"x": "y" * 9000}).encode())) is None
    )  # payload past 8 KiB
    for hostile in ({"a": [1]}, {"a": {"b": {"c": 1}}}, {"a": "z" * 500}, [1], {"a": {"b": [1]}}):
        assert parse_figures(block(json.dumps(hostile).encode())) is None


# ── an unsupported forge operation is named, not a "forge error" (2026-11-28 R7) ──


def _forge_why(exc: Exception) -> SourceStatus:
    """Built exactly as `fr.debt.engine.compute` builds it."""
    return SourceStatus(state="unavailable", why=f"{type(exc).__name__}: {exc}")


def test_an_unsupported_operation_names_the_backend_and_the_tracking_issue() -> None:
    from fr.ghclient import UnsupportedForgeOperation

    st = _forge_why(UnsupportedForgeOperation("list_issues", "gitea"))
    assert source_category("forge", st) == "not supported on gitea (gh#611)"
    st = _forge_why(UnsupportedForgeOperation("list_issues", "gitea", "derio-net/super-fr#611"))
    assert source_category("forge", st) == "not supported on gitea (derio-net/super-fr#611)"


@pytest.mark.parametrize(
    ("backend", "tracked_by"),
    [
        ("Gitea Prod!", "gh#611"),
        ("gitea", "see https://x.invalid"),
        ("gitea\n", "gh#611"),  # review p1-r2: a trailing newline is not fixed-shape
        ("gitea", "gh#611\n"),
        ("gitea", "gh#\uff16\uff11\uff11"),  # review l-security-r1: fullwidth digits
        ("gitea", "d\u0435rio-net/super-fr#611"),  # a Cyrillic homoglyph in the owner
    ],
)
def test_a_token_that_is_not_fixed_shape_never_reaches_the_category(
    backend: str, tracked_by: str
) -> None:
    from fr.ghclient import UnsupportedForgeOperation

    st = _forge_why(UnsupportedForgeOperation("list_issues", backend, tracked_by))
    assert source_category("forge", st) == "not supported by this forge"


def test_any_other_forge_failure_stays_a_forge_error() -> None:
    assert source_category("forge", SourceStatus(state="unavailable", why="GhError: boom")) == (
        "forge error"
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Authorization: Bearer abc.def", "Authorization: Bearer ***"),
        ("authorization=token aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "authorization=token ***"),
        ('-H "Authorization: token s3cr3t"', '-H "Authorization: token ***"'),
        ('"Authorization": "Bearer x"', '"Authorization": "Bearer ***"'),
        ("{'Authorization': 'token x'}", "{'Authorization': 'token ***'}"),
        ("Authorization: Negotiate YIIabc==", "Authorization: Negotiate ***"),
        ("Authorization: s3cr3t", "Authorization: ***"),
        ('Authorization: Digest username="u", response="r"', "Authorization: Digest ***"),
        ("?access_token=abc&x=1", "?access_token=***&x=1"),
        ("private_token=abc", "private_token=***"),
        ("refresh_token=abc", "refresh_token=***"),
        ("id_token=abc", "id_token=***"),
        ("token: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "token: ***"),
        ("token aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "token ***"),
        ("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        (
            "commit aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "commit aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        ),
    ],
)
def test_redact_forge_credentials(text: str, expected: str) -> None:
    from fr.debt.render import redact

    assert redact(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # p1-r1: a schemeless credential never becomes the "scheme" across a line break
        ("Authorization: s3cr3t\nHost: x", "Authorization: ***\nHost: x"),
        ("Authorization: Bearer\nnext", "Authorization: ***\nnext"),
        # p1-r2: a quoted Digest is masked to its matching closing quote, escapes skipped
        (
            '"Authorization": "Digest username=\\"u\\", response=\\"r\\"", "x": 1',
            '"Authorization": "Digest ***", "x": 1',
        ),
        (
            "{'Authorization': 'Digest username=\"u\", response=\"r\"', 'x': 1}",
            "{'Authorization': 'Digest ***', 'x': 1}",
        ),
        # p1-r3: the token parameter separator stays on its line, and a URL path is no parameter
        ("token:\nnext line", "token:\nnext line"),
        ("https://example.com/api/token:foo", "https://example.com/api/token:foo"),
        # negatives that must be kept
        ("the token was rejected", "the token was rejected"),
        ("tokens=3", "tokens=3"),
        ("max_tokens=3", "max_tokens=3"),
        ("token", "token"),
        (
            "https://example.com/commit/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "https://example.com/commit/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        ),
        # the URL-credential rule runs first, and a query token is still masked
        (
            "https://x-access-token:SECRET@example.com/?token=abc",
            "https://***@example.com/?token=***",
        ),
    ],
)
def test_redact_edge_cases(text: str, expected: str) -> None:
    from fr.debt.render import redact

    assert redact(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "a_" * 50000,
        "Authorization:" + " " * 100000,
        "token" + " " * 100000 + "x",
        'Authorization: "Digest ' + "\\\\" * 50000,
    ],
)
def test_redact_is_linear_on_adversarial_input(text: str) -> None:
    import time

    from fr.debt.render import redact

    start = time.perf_counter()
    redact(text)
    assert time.perf_counter() - start < 2.0


def test_debt_cmd_clean_replaces_hidden_characters_and_redacts() -> None:
    from fr.commands.debt_cmd import _clean

    out = _clean("Authorization: token abc​ x\nnext")
    assert out == "Authorization: token ***?x?next"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("token:\n  aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "token:\n  ***"),
        ("access_token:\n    s3cr3t", "access_token:\n    ***"),
        ("https://example.com/my_token=s3cr3t", "https://example.com/my_token=***"),
        ("token:\nnext line", "token:\nnext line"),
        # a scheme before the credential is masked with it, never in its place
        ("giteaToken: token " + "a" * 40, "giteaToken: ***"),
        ('"authToken": "token ' + "a" * 40 + '"', '"authToken": "***"'),
        ("apitoken=token " + "a" * 40, "apitoken=***"),
        ("access_token: token " + "a" * 40, "access_token: ***"),
        ("apiToken: Bearer abcdef next", "apiToken: *** next"),
        ("token: bearer", "token: ***"),
        ("giteaToken: \x1b[32mtoken " + "a" * 40 + "\x1b[0m", "giteaToken: ***"),
        ("apiToken: \x1b[32mBearer\x1b[0m abcdef next", "apiToken: *** next"),
        ("giteaToken: [token " + "a" * 40 + "]", "giteaToken: ***"),
        ("giteaToken: (token " + "a" * 40 + ")", "giteaToken: ***"),
        ("giteaToken: `token " + "a" * 40 + "`", "giteaToken: ***"),
        ("apiToken: [Bearer abcdef]", "apiToken: ***"),
        ("apiToken: v1:token " + "a" * 40, "apiToken: *** ***"),
        # a name that is another's value still masks its own
        ("remote: InvalidToken: access_token: s3cr3t", "remote: InvalidToken: *** ***"),
        ('InvalidToken: "access_token": "s3cr3t"', 'InvalidToken: "***": "***"'),
        ('InvalidToken: refresh_token="s3cr3t"', 'InvalidToken: ***"***"'),
        ("access_token: Bearer token: s3cr3t end", "access_token: *** *** end"),
        ("aToken=x:bToken:Bearer s3cr3t end", "aToken=*** end"),
        ("aToken=one&bToken=two", "aToken=***&bToken=***"),
        # super-fr#1852: any word that ends in `token` is a parameter name
        ("mytoken=3", "mytoken=***"),
    ],
)
def test_redact_yaml_continuation_and_path_names(text: str, expected: str) -> None:
    from fr.debt.render import redact

    assert redact(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("refreshToken=v", "refreshToken=***"),
        ("apiToken: v", "apiToken: ***"),
        ('{"accessToken": "v"}', '{"accessToken": "***"}'),
        ("authtoken=v", "authtoken=***"),
        ("REFRESH_TOKEN=v", "REFRESH_TOKEN=***"),
        ("apiToken:\n  s3cr3t", "apiToken:\n  ***"),
        # left alone: a URL path segment, and words that only contain `token`
        ("https://example.com/token=x", "https://example.com/token=x"),
        ("maxTokens: 5", "maxTokens: 5"),
        ("tokenizer: bpe", "tokenizer: bpe"),
        ("token_count=5", "token_count=5"),
    ],
)
def test_redact_masks_a_parameter_whose_name_ends_in_token(text: str, expected: str) -> None:
    from fr.debt.render import redact

    assert redact(text) == expected


def test_redact_masks_what_follows_every_token_name_whatever_stands_between() -> None:
    """The property the rows above are cases of: whatever text joins one or two names to a
    value, the value is masked."""
    from itertools import product

    from fr.debt.render import redact

    names = ("token", "access_token", "giteaToken", "InvalidToken")
    seps = (": ", "=", ":", '": "', "='", ":\n  ")
    lead = ("", "[", "(", "`", "\x1b[32m", "\x1b[~", "Bearer ", "[Bearer ", "token ")
    firsts = ("", *(n + s + p for n, s, p in product(names, (": ", "=", ': "', ":["), lead[:7])))
    for first, name, sep, before in product(firsts, names, seps, lead):
        text = f"{first}{name}{sep}{before}s3cr3t end"
        assert "s3cr3t" not in redact(text), repr(text)


@pytest.mark.parametrize(
    "unit",
    [
        "\x1b[@",
        "\x1b[~",
        "\x1b[[",
        "\x1b[",
        "\x1b",
        "[",
        "\x1b[0m",
        "token:",
        "xtoken=[",
    ],
)
@pytest.mark.parametrize("end", ["", " x", "token", "token "])
def test_redact_of_a_value_of_terminal_sequences_stays_linear(unit: str, end: str) -> None:
    """Two ways to read one sequence doubled the time with each: 40 of them hung fr. Reading a
    value again for each name inside it takes half a minute at this size, once 0.1 s."""
    import time

    from fr.debt.render import redact

    started = time.monotonic()
    redact("token: " + unit * 40 + end)
    redact("token: " + unit * 20000 + end)
    assert time.monotonic() - started < 5


@pytest.mark.parametrize("text", ["a" * 60000, "ab " * 20000, "xtoken" * 10000])
def test_redact_of_a_token_suffix_stays_linear(text: str) -> None:
    import time

    from fr.debt.render import redact

    start = time.perf_counter()
    redact(text)
    assert time.perf_counter() - start < 2.0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # l-security-r1: an unknown first word is never kept as a scheme
        (
            "curl -H Authorization:s3cr3tvalue -H Accept:json",
            "curl -H Authorization:***",
        ),
        (
            "Authorization: abcdef0123456789abcdef0123456789abcdef01 is invalid",
            "Authorization: ***",
        ),
        ('-H "Authorization: Custom s3cr3t" -H x', '-H "Authorization: ***" -H x'),
        ("Authorization: NTLM TlRMTVNT", "Authorization: NTLM ***"),
        ("authorization: bearer abc next words", "authorization: bearer *** next words"),
        ("Authorization: Bearer\nnext", "Authorization: ***\nnext"),
    ],
)
def test_redact_keeps_only_a_known_scheme(text: str, expected: str) -> None:
    from fr.debt.render import redact

    assert redact(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Authorization: AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20261130, "
            "SignedHeaders=host, Signature=abc123",
            "Authorization: AWS4-HMAC-SHA256 ***",
        ),
        (
            '"Authorization": "SCRAM-SHA-256 c=biws,r=abc,p=def", "x": 1',
            '"Authorization": "SCRAM-SHA-256 ***", "x": 1',
        ),
        ("Authorization: HOBA result=a.b.c", "Authorization: HOBA ***"),
    ],
)
def test_redact_masks_every_parameter_of_a_multi_parameter_scheme(text: str, expected: str) -> None:
    from fr.debt.render import redact

    assert redact(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("\x1b[31mghp_" + "d" * 36 + "\x1b[0m", "\x1b[31m***\x1b[0m"),
        ("\x1b[1;31mtoken " + "a" * 40, "\x1b[1;31mtoken ***"),
        ("\x1b[31mtoken: abc", "\x1b[31mtoken: ***"),
        ("\x1b[31mAuthorization: Digest a, b", "\x1b[31mAuthorization: Digest ***"),
        ("\x1b[31mred\x1b[0m", "\x1b[31mred\x1b[0m"),
        ("\x1bghp_" + "d" * 36, "\x1b***"),
        ("\x1b[ghp_" + "d" * 36, "\x1b[***"),
        ("\x1bAuthorization: Bearer abc", "\x1bAuthorization: Bearer ***"),
        ("token=\x1b[0;31mghp_" + "d" * 36, "token=***"),
        ("token: \x1b[1;32mopaque-secret end", "token: *** end"),
        ("Authorization: Bearer \x1b[1;32mopaque", "Authorization: Bearer ***"),
        ("\x1b[?25hghp_" + "d" * 36, "\x1b[?25h***"),
        ("\x1b[>4;2mghp_" + "d" * 36, "\x1b[>4;2m***"),
        ("\x1b(Bghp_" + "d" * 36, "\x1b(B***"),
    ],
)
def test_redact_masks_a_token_right_after_a_colour_code(text: str, expected: str) -> None:
    """triage-board-fixes l-security-r1: the colour code's last letter is no part of the word."""
    from fr.debt.render import redact

    assert redact(text) == expected
