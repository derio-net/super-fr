"""The one login predicate every triage trust check uses (spec 2026-11-30-forge-text-redaction
R3).

The two GitHub adapters spell a bot account differently: REST gives `x[bot]`, GraphQL gives
`x` (with the account type beside it) and `gh`'s `--json author` gives `app/x`. So a login is
read as an `Account`: its bare name, lowercased, and whether it is a bot (`True`, `False`, or
`None` when the record does not say). An author is a bot when its login ends in `[bot]`,
starts with `app/`, or its record says so.

A configured or derived login (a `pr_authors` entry, the viewer, `BOT_LOGINS`) is read the
same way, with one difference: a bare `x` places no constraint on the kind (`bot` is None),
while `x[bot]` or `app/x` asks for a bot. So a listed `x[bot]` or `app/x` matches only a bot
whose bare login is `x`, never an account of unknown type (a GraphQL record that did not
carry the type) nor a user named `x`; a listed bare `x` matches `x` of either kind. Logins
compare case-insensitively, and an empty login matches nothing.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

_BOT_SUFFIX = "[bot]"
_APP_PREFIX = "app/"


@dataclass(frozen=True)
class Account:
    """A login read for comparison: the bare name, lowercased, and whether it is a bot
    (None: unknown for an author, no constraint for a listed entry)."""

    bare: str
    bot: bool | None


def _split(login: str) -> tuple[str, bool]:
    low = login.strip().lower()
    if low.endswith(_BOT_SUFFIX):
        return low.removesuffix(_BOT_SUFFIX), True
    if low.startswith(_APP_PREFIX):
        return low.removeprefix(_APP_PREFIX), True
    return low, False


def account(login: str, is_bot: bool | None) -> Account:
    """An author: the login's spelling marks a bot, else *is_bot* (the record's word)."""
    bare, spelled_bot = _split(login)
    return Account(bare, True if spelled_bot else is_bot)


def listed(entry: str) -> Account:
    """A configured or derived login: a bot when spelled `x[bot]` or `app/x`, else no
    constraint on the kind (None)."""
    bare, spelled_bot = _split(entry)
    return Account(bare, True if spelled_bot else None)


def typed_login(login: str | None, is_bot: bool | None) -> str | None:
    """*login* with its account type in the spelling: a bot the record gives as a bare `x`
    (GraphQL) is `x[bot]`, for a reader that keeps or passes on only the string, so a bare
    login never passes for the bot (super-fr#1853). None for no login."""
    if not login or is_bot is not True or _split(login)[1]:
        return login or None
    return f"{login}{_BOT_SUFFIX}"


def record_is_bot(record: Mapping[str, object]) -> bool | None:
    """A record's `is_bot` (a comment record, or a `gh --json author` dict): True or False
    when it says, None when it carries no boolean."""
    value = record.get("is_bot")
    return value if isinstance(value, bool) else None


def comment_login(comment: Mapping[str, object]) -> str:
    """The login that wrote *comment*, an App's always spelled `x[bot]` (`typed_login`), for a
    reader that asks what the login may do; "" for a deleted account."""
    author = comment.get("author")
    return typed_login(str(author) if author else None, record_is_bot(comment)) or ""


def matches(login: str | None, is_bot: bool | None, logins: Iterable[str]) -> bool:
    """Whether the author *login* (with its record's *is_bot*) is one of *logins*."""
    if not login:
        return False
    author = account(login, is_bot)
    if not author.bare:
        return False
    for entry in logins:
        want = listed(entry)
        if want.bare == author.bare and (want.bot is None or author.bot is True):
            return True
    return False
