"""What still waits on a post-merge gate since the last final release (spec
2026-10-14-exit-gates R20, R21, §G).

The gate ledger is the merged PRs' labels (`fr.labels.held_gates`): a PR merged since
the last FINAL tag that carries `gate:tester` or `gate:ops-post` without the matching
`gate:<g>-passed` waits. `scripts/release.py` reads the forge itself and hands the
facts to `fr release status --from-json` (no credential), whose JSON says whether it cuts
a release candidate (anything waits, and something installable changed: `release.py`
checks that) or the final (nothing does).

A merge queue's hold (spec 2026-11-19-wave-merge-queue R17, R18) rides the same facts: a
repo is held while its hold is `open` and was refreshed within 24 hours (`hold_verdict`); an
older `open` hold is ignored with a warning, and `drained` and `cleared` holds never hold.

Pure given its inputs: the forge is a two-method protocol, the owed rows a callable,
and the tag and its date are passed in. `fr.commands.release_cmd` wires the real ones.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from fr.gates import FinalEnvs, holds_final
from fr.labels import held_gates, release_holds

SCHEMA = 1
"""The `--json` document's version; `release.py` reads `waiting` from schema 1."""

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
    # labels a write-access, non-bot account added (review t8-a2). A forge without one
    # leaves those passes unverified (held).


class GateStateUnknownError(Exception):
    """A read the gate state needs failed: whether a final may be cut is unknown. Its text
    is `safe_reason`'s (security scan of lens l-errors-r1)."""

    def __init__(self, message: object) -> None:
        from fr.reason_text import safe_reason

        super().__init__(safe_reason(message, 300))


def _verified_pass(forge: ReleaseForge, number: int, labels: list[str]) -> list[str]:
    """*labels*, without each post-merge pass label the forge does not vouch for (t8-a2), and
    without the `ops-pre` pass labels unless the forge verifies the pass (R29c):
    the label from a write-access, non-bot adder and its marker comment from such an author.
    A forge with no verifier leaves the pass unverified; one whose read fails raises
    `GateStateUnknownError` with the error (lens l-errors-r1)."""
    from fr.labels import PRE_PASS_LABELS, post_merge_passes, without_unvouched_passes

    if post_merge_passes(labels):  # t8-a2: a post-merge pass counts only once vouched for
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
            "final": list(self.final),  # additive: release.py reads `waiting`, schema 1 stays
            "owed_rows": (
                None
                if self.owed_rows is None
                else {g: list(rows) for g, rows in self.owed_rows.items()}
            ),
        }


HOLD_FRESH = timedelta(hours=24)
"""R18: an `open` hold refreshed longer ago than this holds no release."""


@dataclass(frozen=True)
class Held:
    """A release held by a merge queue's `open` hold (R18): the scope and wave that hold it
    and when it was last refreshed (None: the hold names no time, which holds)."""

    scope: str
    wave: int | None
    refreshed: str | None

    def to_json(self) -> dict[str, Any]:
        return {"scope": self.scope, "wave": self.wave, "refreshed": self.refreshed}

    def line(self) -> str:
        wave = "between waves" if self.wave is None else f"wave {self.wave}"
        return (
            f"held: the merge queue of scope {self.scope} ({wave}) has the release held "
            f"(hold open, refreshed {self.refreshed or 'at an unknown time'}); it is released "
            "when the queue drains"
        )


@dataclass(frozen=True)
class ReleaseStatus:
    repo: str
    last_final: str | None
    since: str | None
    waiting: tuple[Waiting, ...]
    held: Held | None = None
    warnings: tuple[str, ...] = ()
    hold_unknown: str | None = None  # why the hold could not be read: no final can be confirmed
    # R36b: merged PRs whose every held instance holds the close-out only: no final waits on them
    closeout_only: tuple[Waiting, ...] = ()

    def to_json(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "repo": self.repo,
            "last_final": self.last_final,
            "since": self.since,
            "waiting": [w.to_json() for w in self.waiting],
            "held": None if self.held is None else self.held.to_json(),
            "warnings": list(self.warnings),
            "hold_unknown": self.hold_unknown,
            "closeout_only": [w.to_json() for w in self.closeout_only],
        }


def hold_verdict(
    hold: Mapping[str, Any] | None, now: datetime | None = None
) -> tuple[Held | None, tuple[str, ...]]:
    """R18: whether *hold* (`state`, `scope`, `wave`, `refreshed`, as `release.py` reads the
    ref) holds a release, and the warnings. Only `open` holds, and an `open` one refreshed
    more than 24 hours ago is ignored, warned and named. A missing or unreadable refresh
    time holds (fail closed); `drained`, `cleared` and no hold never do."""
    if not hold or hold.get("state") != "open":
        return None, ()
    now = now or datetime.now(UTC)
    scope = str(hold.get("scope") or "?")
    wave = hold.get("wave")
    refreshed = hold.get("refreshed")
    when: datetime | None = None
    warnings: tuple[str, ...] = ()
    if refreshed:
        try:
            when = _when(str(refreshed))
        except ValueError:
            when = None
        if when is not None and when.tzinfo is None:
            when = None  # a stamp with no zone cannot be compared with the clock
        if when is None:
            warnings = (
                f"the merge queue hold of scope {scope} has an unreadable refresh time "
                f"({str(refreshed)!r}): it is treated as open, so it holds the release until "
                "its queue writes it again or it is cleared with "
                "`git push origin --delete fr-hold/queue`",
            )
    if when is not None and now - when > HOLD_FRESH:
        return None, (
            f"the merge queue hold of scope {scope} was last refreshed {refreshed}, more than "
            "24 hours ago: ignored, so it holds no release; clear it with "
            "`git push origin --delete fr-hold/queue`",
        )
    return Held(scope, wave if isinstance(wave, int) else None,
                str(refreshed) if refreshed else None), warnings  # fmt: skip


def _when(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def release_status(
    *,
    repo: str,
    last_final: str | None,
    since: str | None,
    forge: ReleaseForge,
    owed_rows: Callable[[str], OwedRows | None],
    hold: Mapping[str, Any] | None = None,
    hold_unread: str | None = None,
    now: datetime | None = None,
    final_envs: FinalEnvs = None,
    envs_missing: str | None = None,
) -> ReleaseStatus:
    """Every PR merged after *since* (the last final tag's commit time; None: every
    merged PR) whose labels hold a post-merge gate, oldest merge first. Only PRs merged
    after *since* have their labels read. *hold* is the repo's merge queue hold, if any;
    *hold_unread* says why it could not be read, which leaves the hold unknown.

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
        gates = release_holds(_verified_pass(forge, number, labels))
        if not gates:
            continue
        rows = owed_rows(str(pr.get("headRefName") or ""))
        # R36b: an early ops-pre and a malformed hold always hold; a held instance by its env
        final = tuple(g for g in gates if g not in held_gates(labels) or holds_final(g, final_envs))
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
    held, warnings = hold_verdict(hold, now)
    if final_envs is None and envs_missing:
        warnings = (
            *warnings,
            f"the repo's environments list (`environments:` in .fr/settings.yaml) "
            f"{envs_missing}: every gate instance holds a final until it lists them "
            "(`fr settings init` asks at a terminal)",
        )
    if hold_unread is not None:
        warnings = (
            *warnings,
            f"the merge queue hold could not be read ({hold_unread}): whether a queue holds "
            "the release is unknown, so no final can be confirmed",
        )
    return ReleaseStatus(
        repo, last_final, since, tuple(waiting), held, warnings, hold_unread, tuple(closeout)
    )
