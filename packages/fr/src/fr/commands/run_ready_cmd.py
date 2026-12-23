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
    from fr.run.ready import Answer, Listing, Row

_CONFIG_REF = "refs/remotes/origin/fr-config"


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

    Exit 0 when every run could be read, 1 when one could not (each is named), 2 when the
    origin could not be fetched or the placement branch or default history cannot be read.
    """
    from fr.config import protection
    from fr.placement.merged import ClientMergedPrs, forge_for
    from fr.run import ready
    from fr.settings import SettingsError

    root = resolve_repo_root()
    try:
        main = ready.main_checkout(root)
        origin, unfetched = None, {}
        if no_fetch:
            typer.echo("fr: --no-fetch: reading the last fetch, which may be stale", err=True)
        else:
            origin = ready.fetch(main)
            unfetched = ready.fetch_tracking(main)
        protection.fetched(main, _CONFIG_REF)
        forge, _ = forge_for(main)  # a ClientMergedPrs, or no forge to ask
        strict = forge if isinstance(forge, ClientMergedPrs) else None
        found = ready.listing(root, strict, origin=origin, unfetched=unfetched)
    except ready.FetchError as exc:
        typer.echo(f"fr run ready: {exc}; retry with --no-fetch to read the last fetch", err=True)
        raise typer.Exit(2) from exc
    except SettingsError as exc:
        typer.echo(f"fr run ready: {exc}", err=True)
        raise typer.Exit(2) from exc
    if as_json:
        typer.echo(json.dumps(_as_json(found, fetched=not no_fetch), indent=2, sort_keys=True))
    else:
        for line in _lines(found):
            typer.echo(line)
    raise typer.Exit(1 if found.unreadable else 0)


def _as_json(found: Listing, *, fetched: bool) -> dict[str, Any]:
    return {
        "version": 1,
        "fetched": fetched,
        "runs": [asdict(r) for r in found.rows],
        "delivered": [asdict(r) for r in found.delivered],
        "unreadable": [asdict(u) for u in found.unreadable],
    }


def _lines(found: Listing) -> list[str]:
    if not (found.rows or found.delivered or found.unreadable):
        return ["no live runs"]
    lines = [_row(r) for r in found.rows]
    if found.unreadable:
        lines += ["", "Unreadable:", *(f"  {u.run}: {u.reason}" for u in found.unreadable)]
    if found.delivered:
        names = ", ".join(r.run for r in found.delivered)
        lines += ["", f"{len(found.delivered)} delivered, waiting for their merge: {names}"]
    return lines


def _row(row: Row) -> str:
    unit = row.unit
    step = str(unit.get("step"))
    if unit.get("item"):
        step += f" {unit['item']}"
    parts = [
        row.run,
        step,
        f"station {unit.get('station') or '-'}",
        f"here: {_answer(row.here)}",
        f"elsewhere: {_answer(row.elsewhere)}",
    ]
    if row.withheld:
        parts.append(f"not offered: {', '.join(row.withheld)}")
    return "  ".join(parts)


def _answer(answer: Answer) -> str:
    return "yes" if answer.ready else f"no ({answer.reason})"
