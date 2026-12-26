"""What still waits on a post-merge gate since the last final release (spec
2026-10-14-exit-gates R20, R21, §G).

The gate ledger is the merged PRs' labels (`fr.labels.held_gates`): a PR merged since
the last FINAL tag that carries `gate:tester` or `gate:ops-post` without the matching
`gate:<g>-passed` waits. The release checker hands its forge facts to
`fr release status --from-json`, which decides without credentials whether any gates
still hold a final.

Pure given its inputs: the forge is a two-method protocol, the owed rows a callable,
and the tag and its date are passed in. `fr.commands.release_cmd` wires the real ones.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from fr.gates import FinalEnvs, holds_final
from fr.labels import held_gates, release_holds

SCHEMA = 1
"""The `--json` document's version; `release_forge.py` reads `waiting` from schema 1."""

FINAL_TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
"""A final release tag. An RC tag (`vX.Y.Z-rc.N`) is never "the last final"."""

OwedRows = dict[str, tuple[str, ...]]


def last_final_tag(tags: Iterable[str]) -> str | None:
    """The highest `vX.Y.Z` among *tags*, by version; None when there is none."""
    finals = [(tuple(int(g) for g in m.groups()), t) for t in tags if (m := FINAL_TAG_RE.match(t))]
    return max(finals)[1] if finals else None


class ReleaseForge(Protocol):
    def merged_prs(self) -> list[dict[str, Any]]:
        """Merged PRs (`number, title, url, mergedAt, headRefName`), any order."""
        ...

    def labels(self, number: int) -> list[str]:
        """The label names of merged PR *number*."""
        ...

    # Optional: `ops_pre_verified(number) -> bool`, whether PR *number*'s `ops-pre` pass
    # is verified (R29c), and `vouched_passes(number) -> Sequence[str]`, the post-merge pass
    # labels that count (`fr.triage.ops_pre_pass.vouched_passes`). A forge without one
    # leaves those passes unverified (held). `lifecycle_waits(number) -> Sequence[str]`: the
    # post-merge instances a schema-2 run's published obligations still owe at the PR's
    # landing (spec 2026-12-batch-workflow-solo §D), held whatever the labels say.


class GateStateUnknownError(Exception):
    """A read the gate state needs failed: whether a final may be cut is unknown. Its text
    is `safe_reason`'s (security scan of lens l-errors-r1)."""

    def __init__(self, message: object) -> None:
        from fr.reason_text import safe_reason

        super().__init__(safe_reason(message, 300))


def _verified_pass(forge: ReleaseForge, number: int, labels: list[str]) -> list[str]:
    """*labels*, with each post-merge pass label the forge does not vouch for read as its hold
    (`fr.labels.without_unvouched_passes`), and
    without the `ops-pre` pass labels unless the forge verifies the pass (R29c):
    the label from a write-access, non-bot adder and its marker comment from such an author.
    A forge with no verifier leaves the pass unverified; one whose read fails raises
    `GateStateUnknownError` with the error (lens l-errors-r1)."""
    from fr.labels import PRE_PASS_LABELS, post_merge_passes, without_unvouched_passes

    if post_merge_passes(labels):  # a post-merge pass counts only once vouched for (R7)
        vouch = getattr(forge, "vouched_passes", None)
        try:
            vouched = list(vouch(number)) if vouch is not None else []
        except Exception as exc:  # noqa: BLE001 — unreadable is unknown, never held
            why = f"PR #{number}'s gate passes could not be verified"
            raise GateStateUnknownError(
                exc if str(exc).startswith(why) else f"{why}: {exc}"
            ) from exc
        labels = without_unvouched_passes(labels, vouched)
    if not any(n in labels for n in PRE_PASS_LABELS):
        return labels
    verify = getattr(forge, "ops_pre_verified", None)
    try:
        ok = bool(verify(number)) if verify is not None else False
    except Exception as exc:  # noqa: BLE001 — l-errors-r1: unreadable is unknown, never held
        raise GateStateUnknownError(
            f"PR #{number}'s ops-pre pass could not be verified: {exc}"
        ) from exc
    return labels if ok else [n for n in labels if n not in PRE_PASS_LABELS]


def _lifecycle_waits(forge: ReleaseForge, number: int) -> tuple[str, ...]:
    """What `lifecycle_waits` names for PR *number*; a failed read is unknown, never none."""
    read = getattr(forge, "lifecycle_waits", None)
    if read is None:
        return ()
    try:
        return tuple(read(number))
    except Exception as exc:  # noqa: BLE001 — unreadable is unknown, never "passed"
        raise GateStateUnknownError(
            f"PR #{number}'s typed obligations could not be read: {exc}"
        ) from exc


@dataclass(frozen=True)
class Waiting:
    """A merged PR an unpassed post-merge gate still holds. `owed_rows` maps each held
    gate to its rows not yet `walked`; None when the rows could not be read."""

    number: int
    title: str
    url: str
    merged_at: str
    gates: tuple[str, ...]
    owed_rows: OwedRows | None
    # gates-and-queue R36b: the held instances among `gates` that hold a final (the rest hold
    # the feature's close-out only); every one while the repo lists no environments
    final: tuple[str, ...] = ()

    def to_json(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "title": self.title,
            "url": self.url,
            "merged_at": self.merged_at,
            "gates": list(self.gates),
            "final": list(self.final),  # additive: release_forge.py reads `waiting`, schema 1 stays
            "owed_rows": (
                None
                if self.owed_rows is None
                else {g: list(rows) for g, rows in self.owed_rows.items()}
            ),
        }


@dataclass(frozen=True)
class ReleaseStatus:
    repo: str
    last_final: str | None
    since: str | None
    waiting: tuple[Waiting, ...]
    warnings: tuple[str, ...] = ()
    # R36b: merged PRs whose every held instance holds the close-out only: no final waits on them
    closeout_only: tuple[Waiting, ...] = ()

    def to_json(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "repo": self.repo,
            "last_final": self.last_final,
            "since": self.since,
            "waiting": [w.to_json() for w in self.waiting],
            "warnings": list(self.warnings),
            "closeout_only": [w.to_json() for w in self.closeout_only],
        }


def _when(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def release_status(
    *,
    repo: str,
    last_final: str | None,
    since: str | None,
    forge: ReleaseForge,
    owed_rows: Callable[[str], OwedRows | None],
    final_envs: FinalEnvs = None,
    envs_missing: str | None = None,
) -> ReleaseStatus:
    """Every PR merged after *since* (the last final tag's commit time; None: every
    merged PR) whose labels hold a post-merge gate, oldest merge first. Only PRs merged
    after *since* have their labels read.

    *final_envs* is the repo's environments (gates-and-queue R36b; None: no list): a PR
    whose every held instance is at an environment that holds no final is listed in
    `closeout_only`, not `waiting`. *envs_missing* says why there is no list (the repo lists
    none, or its settings could not be read): every instance then holds a final, which is a
    warning whether or not anything waits."""
    after = _when(since) if since else None
    recent = [
        p
        for p in forge.merged_prs()
        if p.get("mergedAt") and (after is None or _when(str(p["mergedAt"])) > after)
    ]
    waiting: list[Waiting] = []
    closeout: list[Waiting] = []
    for pr in sorted(recent, key=lambda p: _when(str(p["mergedAt"]))):
        number = int(pr["number"])
        labels = forge.labels(number)
        # R29a, #1833 (`release_holds`): an unpassed ops-pre, a held instance, a malformed
        # hold; R29c (review p3-r4): an ops-pre pass counts only once verified
        labels = _verified_pass(forge, number, labels)  # one counted list for both reads
        gates = release_holds(labels)
        typed = _lifecycle_waits(forge, number)  # §D: owed whatever the labels say
        gates = (*gates, *(g for g in typed if g not in gates))
        if not gates:
            continue
        rows = owed_rows(str(pr.get("headRefName") or ""))
        # R36b: an early ops-pre and a malformed hold always hold; a held instance by its env
        instances = held_gates(labels) | set(typed)
        final = tuple(g for g in gates if g not in instances or holds_final(g, final_envs))
        (waiting if final else closeout).append(
            Waiting(
                number=number,
                title=str(pr.get("title") or ""),
                url=str(pr.get("url") or ""),
                merged_at=str(pr["mergedAt"]),
                gates=gates,
                owed_rows=None if rows is None else {g: tuple(rows.get(g, ())) for g in gates},
                final=final,
            )
        )
    warnings: tuple[str, ...] = ()
    if final_envs is None and envs_missing:
        warnings = (
            f"the repo's environments list (`environments:` in .fr/settings.yaml) "
            f"{envs_missing}: every gate instance holds a final until it lists them "
            "(add `environments:` to the settings: on `fr-config` under quiet, or "
            "`fr settings init --repo` at a terminal under the repo placement)",
        )
    return ReleaseStatus(repo, last_final, since, tuple(waiting), warnings, tuple(closeout))
