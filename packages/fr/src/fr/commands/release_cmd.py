"""`fr release status` — what still waits on a post-merge gate (spec 2026-10-14-exit-gates
R21, §G).

Lists every PR merged since the last final tag (`vX.Y.Z`, read from this checkout's
tags) that a `gate:tester` or `gate:ops-post` label still holds, with its owed rows, read
through the forge adapter. `scripts/release_forge.py` does its own forge read (it holds the
release token) and hands the facts to `--from-json FILE`, which never reaches a forge:
fr decides credential-free, through the same `release_status` the forge path calls.
`fr release fragments --from-json FILE` is the same split for where `fr` stood for each
merged PR (spec 2026-12-batch-release-fragment-pin R5): the script reads `fr`'s push log, and
fr places the PRs with the wave driver's `fr.release_fragments.place`. It
touches no registered artifact, so `release` is in
`fr.artifacts.trigger.READ_ONLY_COMMANDS`; a forge read that fails exits 1, never an
empty list, because "nothing waits" would cut a final.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer

from fr.commands.gate_cmd import resolve_target
from fr.gates import PRE_MERGE_HOLD_GATES
from fr.ghclient import RELEASE_PAGE_CAP, GhClient, UnsupportedForgeOperation, branch_moves_of
from fr.hostclient import FORGE_ERRORS, client_for_target
from fr.placement.pushlog import PushLogCutError
from fr.release_status import (
    GateStateUnknownError,
    OwedRows,
    ReleaseStatus,
    last_final_tag,
    release_status,
)

release_app = typer.Typer(
    help="Release gating: what still waits on a post-merge gate since the last final.",
    no_args_is_help=True,
)

_FORGE_FAILURES: tuple[type[Exception], ...] = (*FORGE_ERRORS, UnsupportedForgeOperation)


class ClientReleaseForge:
    """`fr.release_status.ReleaseForge` over a `GhClient`: one bulk merged-PR list, then
    one PR view per PR merged since the tag (no list read carries a merged PR's labels)."""

    def __init__(
        self,
        client: GhClient,
        repo: str,
        limit: int,
        *,
        follows: Callable[[str, str], bool] | None = None,
    ) -> None:
        self.client, self.repo, self.limit = client, repo, limit
        # l-security-r2: whether a merged head follows the head a pass verified, without
        # changing the diff (a checkout's `landed_succession`); None: only the same head counts
        self.follows = follows or (lambda verified, merged: False)
        self.read = 0  # how many merged PRs the list returned

    def merged_prs(self) -> list[dict[str, Any]]:
        prs = self.client.list_prs(self.repo, "merged", self.limit)
        self.read = len(prs)
        return prs

    def labels(self, number: int) -> list[str]:
        return [str(n) for n in self.client.pr_view(self.repo, number).get("labels") or []]

    def ops_pre_verified(self, number: int) -> bool:
        """R29c: the pass label's adder and its marker's author hold write permission, and the
        marker's head is the merged head or one it follows (l-security-r2). A failed read
        raises (l-errors-r1)."""
        from fr.triage.ops_pre_pass import ops_pre_verified

        view = self.client.pr_view(self.repo, number)
        labels = [str(n) for n in view.get("labels") or []]
        return ops_pre_verified(self.client, self.repo, number, labels,
                                merged_head=str(view.get("head_oid") or ""),
                                follows=self.follows)  # fmt: skip

    def vouched_passes(self, number: int) -> tuple[str, ...]:
        """The post-merge pass labels that count (`fr.triage.ops_pre_pass.vouched_passes`). A
        failed read raises (unknown)."""
        from fr.triage.ops_pre_pass import vouched_passes

        labels = [str(n) for n in self.client.pr_view(self.repo, number).get("labels") or []]
        return vouched_passes(self.client, self.repo, number, labels)

    def lifecycle_waits(self, number: int) -> tuple[str, ...]:
        """What the PR's typed obligations still owe (§D): the post-merge instances, and
        `ops-pre` while a run owing it has no release at the merged head (review p5-r6)."""
        from fr.triage.ops_pre_pass import typed_waits

        return typed_waits(self.client, self.repo, number, follows=self.follows)


class FactsReleaseForge:
    """`fr.release_status.ReleaseForge` over the facts `release_forge.py` read from the forge:
    its merged PRs, each with its labels (names, or `{name: ...}` records)."""

    def __init__(self, prs: list[dict[str, Any]]) -> None:
        self.prs = prs
        self._labels = {int(p["number"]): _label_names(p.get("labels")) for p in prs}

    def merged_prs(self) -> list[dict[str, Any]]:
        return self.prs

    def labels(self, number: int) -> list[str]:
        return self._labels.get(number, [])

    def ops_pre_verified(self, number: int) -> bool:
        """What `release_forge.py` read (R29c): `opsPrePass: verified` on the PR's record."""
        return any(
            int(p["number"]) == number and p.get("opsPrePass") == "verified" for p in self.prs
        )

    def vouched_passes(self, number: int) -> list[str]:
        """What `release_forge.py` read (t8-a2): the record's `passesVouched`; none when absent."""
        return _vouched(self.prs, number)

    def lifecycle_waits(self, number: int) -> list[str]:
        """What `release_forge.py` read (§D): the record's `lifecycleWaits`. A record whose
        read failed carries `lifecycleUnread`, which is unknown, never none."""
        for p in self.prs:
            if int(p["number"]) != number:
                continue
            if p.get("lifecycleUnread"):
                raise ValueError(str(p["lifecycleUnread"]))
            raw = p.get("lifecycleWaits")
            return [str(x) for x in raw] if isinstance(raw, list) else []
        return []


def _vouched(prs: list[dict[str, Any]], number: int) -> list[str]:
    """The `passesVouched` of PR *number*'s record: none when it carries no such list."""
    for p in prs:
        if int(p["number"]) == number and isinstance(p.get("passesVouched"), list):
            return [str(x) for x in p["passesVouched"]]
    return []


def _label_names(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(x.get("name") if isinstance(x, dict) else x) for x in raw]


def owed_rows_reader(root: Path, ref: str | None = None) -> Callable[[str], OwedRows | None]:
    """The rows each gate of a run still owes, read at *ref* (default: the default
    branch's tip), as the triage driver reads the gate ledger
    (`fr.triage.ledger.gated_rows_at`); None when they cannot be read."""
    from fr.triage.errors import TriageError
    from fr.triage.gitseam import Checkout
    from fr.triage.ledger import gated_rows_at

    checkout = Checkout(root)
    if ref is None:
        try:
            ref = f"origin/{checkout.default_branch()}"
            checkout.rev_parse(ref)
        except TriageError:
            ref = "HEAD"

    def read(branch: str) -> OwedRows | None:
        if not branch:
            return None
        assert ref is not None
        try:
            ledger = gated_rows_at(checkout, ref, branch, offline=True)
        except TriageError:
            return None
        owed: dict[str, list[str]] = {}
        for row in ledger.rows:
            if not row.walked:
                owed.setdefault(row.gate, []).append(row.id)
        return {g: tuple(ids) for g, ids in owed.items()}

    return read


def _fail(message: str, code: int) -> NoReturn:
    typer.echo(f"fr release status: {message}", err=True)
    raise typer.Exit(code=code)


def _final_envs(root: Path) -> tuple[dict[str, bool] | None, str | None]:
    """The repo's environments and whether each holds a final (gates-and-queue R36b), read
    from its settings on the default branch, or (None, why there is no list): the repo
    lists none, or its settings could not be read. Every instance then holds a final."""
    from fr.settings import SettingsError, load_settings

    try:
        envs = load_settings(root).settings.final_envs()
    except SettingsError as exc:
        return None, f"could not be read ({' '.join(str(exc).split()) or type(exc).__name__})"
    return envs, None if envs is not None else "lists none"


def _from_facts(root: Path, path: Path) -> ReleaseStatus:
    """The decision over *path*'s facts: no forge, no credential (exit-gates R21)."""
    try:
        facts = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        _fail(f"cannot read the facts in {path}: {exc}", 2)
    prs = facts.get("prs") if isinstance(facts, dict) else None
    if not isinstance(prs, list) or not all(isinstance(p, dict) for p in prs):
        _fail(f"{path} has no `prs` list of PR records", 2)
    envs, envs_unread = _final_envs(root)
    try:
        return release_status(
            repo=str(facts.get("repo") or ""),
            last_final=facts.get("last_final") or None,
            since=facts.get("since") or None,
            forge=FactsReleaseForge(prs),
            owed_rows=owed_rows_reader(root, "HEAD"),
            final_envs=envs,
            envs_missing=envs_unread,
        )
    except (KeyError, TypeError, ValueError) as exc:
        _fail(f"{path} holds a malformed PR record: {exc}", 2)


def _from_forge(root: Path, repo: str | None, host: str | None, limit: int) -> ReleaseStatus:
    from fr.triage.errors import TriageError
    from fr.triage.gitseam import git

    try:  # p7-r7: the last final tag is only as current as this checkout's tags
        git(["fetch", "--quiet", "--tags", "origin"], root)
    except TriageError as exc:
        typer.echo(
            f"fr release status: could not fetch tags ({exc}); "
            "assuming this checkout's tags are current",
            err=True,
        )
    try:
        tag, since = _last_final(root)
    except TriageError as exc:
        _fail(str(exc), 2)
    slug, forge_host = resolve_target(repo, host, root)
    envs, envs_unread = _final_envs(root)
    forge = None
    try:
        client = client_for_target(slug, forge_host, root)
        forge = ClientReleaseForge(client, slug, limit, follows=_follows(root))
        status = release_status(
            repo=slug,
            last_final=tag,
            since=since,
            forge=forge,
            owed_rows=owed_rows_reader(root),
            final_envs=envs,
            envs_missing=envs_unread,
        )
    except _FORGE_FAILURES as exc:
        _fail(f"cannot read {slug}'s merged PRs on {forge_host}: {exc}", 1)
    except GateStateUnknownError as exc:  # l-errors-r1: never read as a held PR
        _fail(f"the gate state of {slug} is unknown: {exc}", 1)
    if forge.read >= limit:
        typer.echo(
            f"fr release status: the merged-PR read returned {forge.read} PRs, its --limit: "
            f"older PRs merged since {tag or 'the start'} may be missing; raise --limit",
            err=True,
        )
    return status


def _follows(root: Path) -> Callable[[str, str], bool]:
    """Whether a merged head follows a verified one by a clean succession, in *root*."""
    from fr.triage.gitseam import Checkout

    return Checkout(root).landed_succession


def _last_final(root: Path) -> tuple[str | None, str | None]:
    """(the last final tag, its commit's ISO time) in the checkout at *root*."""
    from fr.triage.gitseam import git

    tag = last_final_tag(git(["tag", "--list", "v*"], root).split())
    if tag is None:
        return None, None
    return tag, git(["log", "-1", "--format=%cI", f"refs/tags/{tag}"], root).strip()


@release_app.command("status")
def status_command(
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
    repo: Annotated[
        str | None,
        typer.Option("--repo", help="OWNER/REPO; default: this checkout's origin."),
    ] = None,
    host: Annotated[
        str | None,
        typer.Option("--host", help="The forge host; default: the origin's, else github.com."),
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", help="How many merged PRs to read, newest first.")
    ] = 200,
    from_json: Annotated[
        Path | None,
        typer.Option(
            "--from-json",
            help="Decide from these facts (repo, last_final, since, prs with labels); "
            "never reaches a forge.",
        ),
    ] = None,
) -> None:
    """List every PR merged since the last final tag that still waits on a post-merge gate."""
    from fr.triage.errors import TriageError
    from fr.triage.gitseam import Checkout

    try:
        root = Checkout.at(None).path
    except TriageError as exc:
        _fail(str(exc), 2)
    if from_json is not None:
        status = _from_facts(root, from_json)
    else:
        status = _from_forge(root, repo, host, limit)
    if as_json:
        typer.echo(json.dumps(status.to_json(), indent=2))
        return
    typer.echo(f"last final: {status.last_final or '(none)'}")
    for warning in status.warnings:
        typer.echo(f"warning: {warning}", err=True)
    for w in (*status.waiting, *status.closeout_only):
        typer.echo(f"#{w.number} {w.title} ({w.url})")
        for gate in w.gates:
            rows = None if w.owed_rows is None else w.owed_rows.get(gate, ())
            owed = "rows unreadable" if rows is None else (", ".join(rows) or "no row")
            if gate in PRE_MERGE_HOLD_GATES:  # R29a: it merged before this gate passed
                typer.echo(f"  gate:{gate}: merged before its pre-merge gate passed")
                continue
            # R36b: each waiting instance holds the final or the close-out only
            role = "holds the final" if gate in w.final else "holds the close-out only"
            typer.echo(f"  gate:{gate} ({role}) owes: {owed}")
    if not status.waiting:
        typer.echo("nothing waits on a post-merge gate that holds a final: a final may be cut")
        return
    typer.echo(f"{len(status.waiting)} PR(s) wait: a release now is an RC")


FRAGMENTS_SCHEMA = 1
"""The schema of `fr release fragments`' file and answer (`scripts/release_forge.py`'s
`FRAGMENTS_SCHEMA`)."""


@release_app.command("fragments")
def fragments_command(
    from_json: Annotated[
        Path,
        typer.Option(
            "--from-json",
            help="The release's `fr` commit, the pages of `fr`'s activity log, the merged PRs "
            "and the PRs merged from each head before; never reaches a forge.",
        ),
    ],
) -> None:
    """Print where `fr` stood for each merged PR, by its push log, as the wave driver places it.

    Exit 1 when that cannot be told for a PR, 2 on a malformed file.
    """
    from fr.placement.pushlog import PushLog
    from fr.release_fragments import PlaceError, PlaceGitError, RepoGit, place
    from fr.triage.errors import TriageError
    from fr.triage.gitseam import Checkout

    def fail(message: str, code: int) -> NoReturn:
        typer.echo(f"fr release fragments: {message}", err=True)
        raise typer.Exit(code=code)

    try:
        root = Checkout.at(None).path
        doc = json.loads(from_json.read_text())
    except (OSError, ValueError, TriageError) as exc:
        fail(f"cannot read {from_json}: {exc}", 2)
    why = _fragments_doc_problem(doc)
    if why is not None:
        fail(f"{from_json}: {why}", 2)
    log = PushLog(branch_moves_of(_replayed(doc["pages"]), RELEASE_PAGE_CAP))
    try:
        placed = place(doc["prs"], doc["earlier"], doc["fr_commit"], log, RepoGit(root, "HEAD"))
    except (PlaceError, PlaceGitError) as exc:
        fail(str(exc), 1)
    typer.echo(json.dumps({"schema": FRAGMENTS_SCHEMA, "prs": placed}))


def _fragments_doc_problem(doc: object) -> str | None:
    """Why *doc* is no `fr release fragments` file, None when it is one."""
    if not isinstance(doc, dict) or doc.get("schema") != FRAGMENTS_SCHEMA:
        return f"not a schema-{FRAGMENTS_SCHEMA} document"
    if not isinstance(doc.get("fr_commit"), str) or not doc["fr_commit"]:
        return "`fr_commit` names no commit"
    pages = doc.get("pages")
    if not isinstance(pages, list) or not all(
        isinstance(p, dict) and isinstance(p.get("entries"), list) and "next" in p for p in pages
    ):
        return "`pages` is not a list of activity pages"
    prs = doc.get("prs")
    if not isinstance(prs, list) or not all(isinstance(p, dict) for p in prs):
        return "`prs` is not a list of PR records"
    earlier = doc.get("earlier")
    if not isinstance(earlier, dict) or not all(
        isinstance(v, list) and all(isinstance(p, dict) for p in v) for v in earlier.values()
    ):
        return "`earlier` is not a map of head branch to PR records"
    return None


def _replayed(pages: list[dict[str, Any]]) -> Callable[[str | None], tuple[list[Any], str | None]]:
    """The pages a script read, answered in their order; a page past the last one read is a
    cut, never the end of the branch."""
    read = iter(pages)

    def fetch(_cursor: str | None) -> tuple[list[Any], str | None]:
        page = next(read, None)
        if page is None:
            raise PushLogCutError("the pages read end there")
        return page["entries"], page["next"]

    return fetch


@release_app.command("protection")
def protection_command(
    from_json: Annotated[
        Path,
        typer.Option(
            "--from-json",
            help="The configuration branch's effective rules (`GET repos/<repo>/rules/branches/"
            "<b>`); never reaches a forge.",
        ),
    ],
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Judge a branch's rules: exit 0 when they enforce an approved-pull-request rule, 1 if not.

    The release runs only on fragments read from a configuration branch the forge protects.
    """
    from fr.config.protection import judge_rules

    try:
        reply = json.loads(from_json.read_text())
    except (OSError, ValueError) as exc:
        _fail(f"cannot read {from_json}: {exc}", 2)
    reason = judge_rules(reply)
    if as_json:
        typer.echo(json.dumps({"enforced": reason is None, "reason": reason}))
    else:
        typer.echo("enforced" if reason is None else f"not enforced: {reason}")
    raise typer.Exit(0 if reason is None else 1)
