"""The one login predicate (spec 2026-11-30-forge-text-redaction R3)."""

from __future__ import annotations

import pytest

from fr.triage.logins import Account, account, listed, matches


@pytest.mark.parametrize(("login", "is_bot"), [("app/x", None), ("X[bot]", None), ("x", True)])
def test_a_bot_author_in_any_spelling_is_the_bare_login_marked_bot(login, is_bot):
    assert account(login, is_bot) == Account("x", True)


def test_an_author_keeps_the_type_its_record_gives():
    assert account("x", False) == Account("x", False)
    assert account("x", None) == Account("x", None)


def test_a_listed_entry_constrains_the_kind_only_when_it_names_a_bot():
    assert listed("x[bot]") == Account("x", True)
    assert listed("app/x") == Account("x", True)
    assert listed("X") == Account("x", None)


@pytest.mark.parametrize(("login", "is_bot"), [("x[bot]", None), ("app/x", None), ("x", True)])
def test_a_listed_bot_matches_that_bot_in_every_spelling(login, is_bot):
    assert matches(login, is_bot, {"x[bot]"})
    assert matches(login, is_bot, {"app/x"})


@pytest.mark.parametrize(("login", "is_bot"), [("x", None), ("x", False), ("y[bot]", None)])
def test_a_listed_bot_never_matches_an_account_not_known_to_be_that_bot(login, is_bot):
    assert not matches(login, is_bot, {"x[bot]"})


@pytest.mark.parametrize(
    ("login", "is_bot"),
    [("x", None), ("X", None), ("x[bot]", None), ("app/x", None), ("x", False), ("x", True)],
)
def test_a_listed_bare_login_matches_either_kind(login, is_bot):
    assert matches(login, is_bot, {"x"})


def test_nothing_matches_an_empty_list_or_an_empty_login():
    assert not matches("x", None, set())
    assert not matches("", None, {"x", ""})
    assert not matches(None, None, {"x", ""})
    assert not matches("[bot]", True, {"[bot]", "app/"})
