"""`fr run ready [--json] [--no-fetch]` (spec 2026-12-batch-ready-tickets R1, R5, R8-R10).

Defined here, never in `commands/run_cmd.py` (its line budget): importing this module
registers the command on `run_app`, and `fr.cli` imports it after `run_app`.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

import typer

from fr.commands.common import resolve_repo_root
from fr.commands.run_cmd import run_app

if TYPE_CHECKING:
    from fr.run.ready.model import Answer, Listing, Row


@run_app.command("ready")
def ready_cmd(
    as_json: bool = typer.Option(False, "--json", help="Print the listing as JSON."),
    no_fetch: bool = typer.Option(
        False, "--no-fetch", help="Read what was last fetched; start no git network process."
    ),
) -> None:
    """List the next ticket of every live run, whether it can start here or elsewhere, and why
    not. It fetches the origin's branches first (and each stealth run's tracking branch),
    moving remote-tracking refs and nothing else; it starts and writes nothing else.

    Exit 0 when everything could be read, 1 when a run, a workspace or a record could not
    (each is named), 2 when the origin could not be fetched or the placement branch or
    default history cannot be read.
    """
    from fr.reason_text import safe_reason
    from fr.run.ready import listing
    from fr.run.ready.model import READ_ERRORS
    from fr.run.ready.refresh import FetchError, refresh

    root = resolve_repo_root()
    if no_fetch:
        typer.echo("fr: --no-fetch: reading the last fetch, which may be stale", err=True)
    try:
        found = listing(root, got=refresh(root, fetch=not no_fetch))
    except READ_ERRORS as exc:
        hint = "; retry with --no-fetch to read the last fetch"
        said = safe_reason(exc, limit=_REFUSAL)
        typer.echo(f"fr run ready: {said}{hint if isinstance(exc, FetchError) else ''}", err=True)
        raise typer.Exit(2) from exc
    if as_json:
        typer.echo(json.dumps(_as_json(found, fetched=not no_fetch), indent=2, sort_keys=True))
    else:
        typer.echo(_printed(found))
    raise typer.Exit(1 if found.unreadable else 0)


def _as_json(found: Listing, *, fetched: bool) -> dict[str, Any]:
    return {
        "version": 1,
        "fetched": fetched,
        "runs": [asdict(r) for r in found.rows],
        "delivered": [asdict(r) for r in found.delivered],
        "unreadable": [asdict(u) for u in found.unreadable],
    }


_REFUSAL = 1000


def _printed(found: Listing) -> str:
    """The text, a line for each of `_lines`: what a pushed cursor or a name in it says can
    neither end a line nor reach the terminal as a control sequence."""
    return "\n".join(
        "".join(c if c.isprintable() else "\ufffd" for c in line) for line in _lines(found)
    )


def _lines(found: Listing) -> list[str]:
    blocks = [_block(row) for row in found.rows]
    if found.unreadable:
        blocks.append(["Unreadable:", *(f"  {u.run}: {u.reason}" for u in found.unreadable)])
    if found.delivered:
        names = ", ".join(r.run for r in found.delivered)
        blocks.append([f"{len(found.delivered)} delivered, waiting for their merge: {names}"])
    spaced = [line for block in blocks for line in (*block, "")]
    return spaced[:-1] or ["no live runs"]


def _block(row: Row) -> list[str]:
    unit = row.unit
    said = [("next", " ".join(str(unit[k]) for k in ("step", "item") if unit.get(k)))]
    if unit.get("station"):
        said.append(("station", str(unit["station"])))
    if row.here == row.elsewhere:
        said.append(("here, elsewhere", _answer(row.here)))
    else:
        said += [("here", _answer(row.here)), ("elsewhere", _answer(row.elsewhere))]
    if row.withheld:
        said.append(("not offered", ", ".join(row.withheld)))
    return [row.run, *(f"  {label:<15}  {text}" for label, text in said)]


def _answer(answer: Answer) -> str:
    return "yes" if answer.ready else f"no: {answer.reason}"
