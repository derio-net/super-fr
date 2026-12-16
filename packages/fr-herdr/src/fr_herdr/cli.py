"""`fr-herdr` — the herdr adapter's console script (spec 2026-10-06 §A, R1/R4/R5).

`restart-idle` resumes idle Claude or freshly recovers managed OpenCode, so the sessions
pick up the plugins `post_merge` just installed. It acts on the host the environment names
(herdr, or hc: herdr-core), or on the one `--host` names. `repair <address>` makes an hc
restart's checkpoint active again once the harness fr recorded is back in that terminal.
argparse, no Typer: `fr-herdr` depends only on `fr` and `fr-dispatch`.

Exit codes (R4): 0 when no pane failed, 1 when any pane failed, 2 on a refusal (no host, outside
a herdr or hc terminal, or the host could not be asked; for `repair`, a terminal it cannot
repair).
"""

from __future__ import annotations

import argparse
import math
import sys

from fr.session_age import FRESH_SESSION_GRACE

from fr_herdr import _hc, hc_restart, managed, restart
from fr_herdr._herdr import HerdrError
from fr_herdr.hc_runner import HerdrCoreRunner
from fr_herdr.host import host_from_env
from fr_herdr.runner import HerdrRunner


def _grace(text: str) -> float:
    """`--grace`: a finite number of seconds, at least 0. Only `0` turns the age check off
    (spec 2026-12-01-restart-fresh-sessions R3), so a negative or non-finite value is
    refused, never read as `0`."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number of seconds: {text!r}") from None
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(f"must be a finite number of seconds, 0 or more: {text!r}")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fr-herdr", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    idle = sub.add_parser(
        "restart-idle",
        help="resume idle Claude or recover managed OpenCode fresh (dry run without --yes)",
    )
    idle.add_argument("--yes", action="store_true", help="restart; without it, print the plan")
    idle.add_argument(
        "--exclude", action="append", default=[], metavar="PANE", help="skip this pane (repeatable)"
    )
    idle.add_argument(
        "--grace",
        type=_grace,
        default=FRESH_SESSION_GRACE.total_seconds(),
        metavar="SECONDS",
        help="skip a claude process younger than this (default 600; 0 turns the check off)",
    )
    idle.add_argument(
        "--host",
        choices=("herdr", "hc"),
        help="the terminal host to act on (default: the one this terminal runs in)",
    )
    idle.add_argument(
        "--discard-drafts",
        "--omp-discard-drafts",
        dest="discard_drafts",
        action="store_true",
        help="restart sessions whose input box may hold a draft, discarding it (fr cannot see "
        "one under hc, nor in an omp pane); without it every hc and omp session is skipped",
    )
    fix = sub.add_parser(
        "repair",
        help="make an hc restart's checkpoint active once its harness is back (dry run without "
        "--yes)",
    )
    fix.add_argument("address", help="the hc terminal the failed restart named")
    fix.add_argument("--yes", action="store_true", help="repair; without it, say what would change")
    return parser


def _repair(args: argparse.Namespace) -> int:
    refusal = HerdrCoreRunner().preflight([])
    if refusal:
        print(f"fr-herdr: {refusal}", file=sys.stderr)
        return 2
    try:
        print(hc_restart.repair(args.address, yes=args.yes))
    except (managed.ManagedError, _hc.HcError) as exc:
        print(f"fr-herdr: {exc}", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "repair":
        return _repair(args)
    host = args.host or host_from_env()
    if host is None:
        print(
            "fr-herdr: not inside a herdr or hc terminal (HERDR_ENV and HC_TERMINAL_ID are "
            "both unset); run it there, or name the host with --host herdr|hc",
            file=sys.stderr,
        )
        return 2
    # The runner's own predicate: a host is never driven from outside a session (R5).
    refusal = (HerdrCoreRunner() if host == "hc" else HerdrRunner()).preflight([])
    if refusal:
        print(f"fr-herdr: {refusal}", file=sys.stderr)
        return 2
    try:
        if host == "hc":
            report = hc_restart.restart_idle(
                yes=args.yes,
                exclude=tuple(args.exclude),
                grace=args.grace,
                discard_drafts=args.discard_drafts,
            )
        else:
            report = restart.restart_idle(
                yes=args.yes,
                exclude=tuple(args.exclude),
                grace=args.grace,
                omp_discard_drafts=args.discard_drafts,
            )
    except (HerdrError, _hc.HcError) as exc:
        print(f"fr-herdr: {exc}", file=sys.stderr)
        return 2
    for line in report.lines:
        print(line.render())
        if line.resume:
            print(f"  resume: {line.resume}")
    if report.dry_run:
        print("dry run: nothing was sent; pass --yes to restart")
    print(report.summary())
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
