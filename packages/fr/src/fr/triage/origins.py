"""Defect origins: where did the issues filed in a window come from (wave-driver R10, R20).

The same engine-and-skill split as the rest of `fr triage`:

- **collect** reads the issues created since a date through the existing `Forge` seam
  and writes `origins-facts.json` (state, closing PRs, hours to close). Nothing is
  classified here.
- **origins.yaml** is the agent's: per issue a category (what the defect IS), a source
  (who found it), the PR it relates to, a severity and a reason; plus optional
  `causes:` whose `batches:` the page's conclusion links to the triage batches that
  address them.
- **check** names the issues with no classification, classifications for issues the
  facts do not hold (never pruned), the classification's date and the issues the scope's
  `facts.json` holds that were filed in the window but not collected yet. **render** writes
  the Origins page on the shared page components (`fr.triage.components`); it neither
  collects nor classifies.

A figure the inputs do not support is an em dash, never a zero. Pure render: no clock,
no forge, same inputs give the same bytes.
"""

from __future__ import annotations

import json
import math
import re
import shlex
import statistics
import urllib.parse
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from fr.triage.collect import (
    ORIGINS_ISSUE_LIST_FIELDS,
    REPO_LIMIT,
    Associations,
    Forge,
    _with_associations,
    parse_prs,
    read_config_lenient,
    scope_repos,
)
from fr.triage.components import (
    REPORT_CSS,
    Linker,
    fold,
    noun,
    page,
    plural,
    show_all,
    stamp_text,
)
from fr.triage.errors import ForgeError, TriageError
from fr.triage.filters import (
    FILTER_CSS,
    FILTER_SCRIPT,
    Dimension,
    filter_bar,
    item_attrs,
    noting,
    place,
)
from fr.triage.fragments import Entry, Resolved, splice
from fr.triage.intake import _admitted_otherwise, intake_trusted
from fr.triage.logins import matches, record_is_bot, typed_login
from fr.triage.model import (
    KEY_RE,
    Facts,
    Issue,
    Judgements,
    Scope,
    TriageConfig,
    claim_trusted,
    issue_key,
    normalize_key,
)
from fr.triage.records import Records, esc, forge_records, issue_title, record
from fr.triage.render import share
from fr.triage.shell import Source as PageSource
from fr.triage.shell import page_shell
from fr.triage.timestamps import parse_aware, parse_day

CATEGORIES = ("latent", "regression", "new-feature", "leftover", "gap", "duplicate")
SOURCES = ("pipeline", "recording", "hand")
SEVERITIES = ("low", "med", "high")
Category = Literal["latent", "regression", "new-feature", "leftover", "gap", "duplicate"]
Source = Literal["pipeline", "recording", "hand"]
Severity = Literal["low", "med", "high"]
LEADERBOARDS: tuple[Category, ...] = ("new-feature", "leftover")

FACTS_FILE = "origins-facts.json"
CLASSIFICATION_FILE = "origins.yaml"
# The generated sections, in the order R7 gives (Coverage first: 2026-12-batch-origins-freshness
# R3); fragments interleave where the manifest says.
GENERATED = (
    "coverage",
    "origin-counts",
    "conclusion",
    "filings-per-day",
    "time-to-fix",
    "leaderboards",
    "issues",
)
# origins-facts.json: 2 withholds an outsider's titles (forge-text-redaction R5); a schema-1
# file loads with every title empty, since it may hold outsiders' text.
FACTS_SCHEMA = 2
FACTS_READS = (1, 2)
CLASSIFICATION_SCHEMA = 3  # origins.yaml: what fr reads newest; 1 and 2 still load
CLASSIFICATION_READS = (1, 2, 3)
ISSUE_LIMIT = 1000
PR_LIMIT = 1000
DASH = "—"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- facts


class ClosingPr(_Strict):
    repo: str
    number: int
    title: str
    url: str


class OriginIssue(_Strict):
    key: str
    repo: str
    number: int
    title: str
    labels: list[str] = []
    url: str
    created_at: str
    closed_at: str | None = None
    state: Literal["open", "closed"]
    reason: Literal["completed", "not_planned"] | None = None
    closing_prs: list[ClosingPr] = []
    hours_to_close: float | None = None


class MergedPr(_Strict):
    """A PR merged on or after the window's start (R15): what a leaderboard row shows."""

    repo: str
    number: int
    title: str
    url: str
    merged_at: str


class OriginsFacts(_Strict):
    scope: str
    since: str
    collected_at: str
    issues: list[OriginIssue]
    prs: list[MergedPr] = []  # a file an earlier fr wrote has none: "not collected"
    warnings: list[str] = []


def parse_since(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise TriageError(f"--since must be a date YYYY-MM-DD, got {text!r}") from exc


def _parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


_UNDATED = date.min  # a full page with no creation date at all: no --since can be named


def _short_of(rows: list[dict[str, Any]], limit: int, cutoff: datetime) -> date | None:
    """The day of the oldest row read when a full page may stop short of *cutoff*, else None
    (`_UNDATED` when no row in the page carries a creation date).

    `gh` lists issues and PRs newest first, so a page that came back below its limit is
    everything, and a full one is complete exactly when some row in it predates the
    window. Otherwise every row created after the oldest one read was read, but earlier
    rows inside the window, that day's included, were not: the day after it is the
    earliest `--since` the page covers.
    """
    if len(rows) < limit:
        return None
    created = [_parse_time(r["createdAt"]) for r in rows if r.get("createdAt")]
    if any(c < cutoff for c in created):
        return None
    return min(created).date() if created else _UNDATED


def collect_origins(
    forge: Forge,
    scope: Scope,
    *,
    since: date,
    now: datetime,
    issue_limit: int = ISSUE_LIMIT,
    pr_limit: int = PR_LIMIT,
    repo_limit: int = REPO_LIMIT,
) -> OriginsFacts:
    """The issues created on or after *since* in *scope*, with how each one ended.

    Closing PRs are the MERGED PRs whose closing references name the issue (a PR closed
    unmerged closed nothing). The same one PR list per repo gives `prs`: the PRs merged on
    or after *since*, which the leaderboards show (R15). In org and group scope a repo that
    cannot be read is a warning and the rest collect; in repo scope it is the error.

    Each list is one newest-first page. A window that page does not reach the start of
    is refused (`TriageError`), naming a `--since` the page does cover and the limit
    flags, rather than collected with its oldest rows silently missing (gh#888). One
    short repo refuses the whole scope: a partial count is never written.
    """
    repos, truncations = scope_repos(forge, scope, repo_limit=repo_limit)
    cutoff = datetime(since.year, since.month, since.day, tzinfo=UTC)
    out: list[OriginIssue] = []
    merged: list[MergedPr] = []
    short: list[tuple[str, str, int, date]] = []  # (list, its flag, limit, oldest day read)
    warnings: list[str] = [
        f"{t.target}: repo list hit its limit ({t.limit}); repos may be missing"
        for t in truncations
    ]
    collected = 0
    viewer = forge.viewer_login() or None  # unreadable: the error propagates, nothing is kept
    associations: Associations = {}
    for repo in repos:
        try:
            config = read_config_lenient(forge, repo)[0] or TriageConfig()
            trusted = claim_trusted(config, viewer)
            raw_issues = forge.list_issues(
                repo=repo, state="all", limit=issue_limit, fields=ORIGINS_ISSUE_LIST_FIELDS
            )
            raw_prs = forge.list_prs(repo=repo, state="all", limit=pr_limit)
            raw_issues = _with_associations(
                forge,
                repo,
                raw_issues,
                intake_trusted(config, viewer),
                issue_limit,
                associations,
                state="all",
            )
        except TriageError as exc:
            if scope.kind == "repo":
                raise
            warnings.append(f"skipped {repo}: {exc}")
            continue
        collected += 1
        if len(raw_prs) >= pr_limit:
            # Newest created first: a PR created before the page's oldest but merged in the
            # window is beyond it, so the leaderboards may show it as "not collected".
            warnings.append(
                f"{repo}: the PR list hit its limit ({pr_limit}); a PR created before the "
                "oldest one read but merged since --since is not collected"
            )
        for what, rows, limit in (("issue", raw_issues, issue_limit), ("PR", raw_prs, pr_limit)):
            if (oldest := _short_of(rows, limit, cutoff)) is not None:
                short.append((f"{repo}'s {what} list", f"--{what.lower()}-limit", limit, oldest))
        closing: dict[int, list[ClosingPr]] = {}
        owner, name = repo.lower().split("/", 1)
        for pr, refs in parse_prs(repo, raw_prs):
            if pr.state != "MERGED":
                continue
            if pr.merged_at and _parse_time(pr.merged_at) >= cutoff:
                merged.append(
                    MergedPr(
                        repo=repo,
                        number=pr.number,
                        title=_pr_title(pr.title, pr.author, trusted),
                        url=pr.url,
                        merged_at=pr.merged_at,
                    )
                )
            for ref_owner, ref_name, number in refs:
                if (ref_owner, ref_name) == (owner, name):
                    closing.setdefault(number, []).append(
                        ClosingPr(
                            repo=repo,
                            number=pr.number,
                            title=_pr_title(pr.title, pr.author, trusted),
                            url=pr.url,
                        )
                    )
        for raw in raw_issues:
            created = raw.get("createdAt")
            if not created or _parse_time(created) < cutoff:
                continue
            out.append(_origin_issue(repo, raw, closing.get(raw["number"], []), trusted))
    if not collected:
        raise ForgeError(f"no repo of {scope.target} could be read: " + "; ".join(warnings))
    if short:
        read = "; ".join(
            f"{what} returned its newest {limit}"
            + ("" if oldest == _UNDATED else f", none created before {oldest.isoformat()}")
            for what, _, limit, oldest in short
        )
        flags = " or ".join(sorted({flag for _, flag, _, _ in short}))
        latest = max(oldest for *_, oldest in short)
        covered = latest + timedelta(days=1)
        narrower = (
            f"re-run with --since {covered.isoformat()} or later, or raise {flags}"
            if latest != _UNDATED and covered <= now.astimezone(UTC).date()
            else f"raise {flags}"
        )
        raise TriageError(
            f"the window is wider than one page of rows, so its counts would be partial: "
            f"{read}. To read it whole, {narrower}."
        )
    out.sort(key=lambda i: (i.repo.lower(), i.number))
    return OriginsFacts(
        scope=scope.target,
        since=since.isoformat(),
        collected_at=now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        issues=out,
        prs=sorted(merged, key=lambda p: (p.repo.lower(), p.number)),
        warnings=warnings,
    )


def _pr_title(title: str, author: str | None, trusted: frozenset[str]) -> str:
    """A PR's title kept only when its *author* is in the repo's claim-trust set, else "" so
    an outsider's text never reaches the facts (spec 2026-11-30-forge-text-redaction R5)."""
    return title if matches(author, None, trusted) else ""


def _issue_title(raw: dict[str, Any], trusted: frozenset[str]) -> str:
    """An issue's title kept only when intake admits its author by login, association or
    the debt bot's marker, else "" (R5). The `ready-fr` label alone never keeps it: the
    admit marker is not read here, so such an issue fails closed."""
    author = raw.get("author")
    login = author.get("login") if isinstance(author, dict) else None
    is_bot = record_is_bot(author) if isinstance(author, dict) else None
    association = str(raw.get("authorAssociation") or "").upper() or None
    body = raw.get("body") or ""
    if login and matches(str(login), is_bot, trusted):
        return str(raw["title"])
    typed = typed_login(str(login) if login else None, is_bot)
    admitted = _admitted_otherwise(typed, association, frozenset(), body)
    return str(raw["title"]) if admitted else ""


def _origin_issue(
    repo: str, raw: dict[str, Any], closing: list[ClosingPr], trusted: frozenset[str]
) -> OriginIssue:
    closed = raw.get("closedAt") or None
    is_closed = str(raw.get("state", "")).upper() == "CLOSED" or closed is not None
    reason_raw = str(raw.get("stateReason") or "").upper()
    reason = (
        {"COMPLETED": "completed", "NOT_PLANNED": "not_planned"}.get(reason_raw)
        if is_closed
        else None
    )
    hours = (
        round((_parse_time(closed) - _parse_time(raw["createdAt"])).total_seconds() / 3600, 2)
        if closed
        else None
    )
    return OriginIssue(
        key=issue_key(repo, raw["number"]),
        repo=repo,
        number=raw["number"],
        title=_issue_title(raw, trusted),
        labels=[label["name"] for label in raw.get("labels") or []],
        url=raw["url"],
        created_at=raw["createdAt"],
        closed_at=closed,
        state="closed" if is_closed else "open",
        reason=reason,  # type: ignore[arg-type]
        closing_prs=closing,
        hours_to_close=hours,
    )


def write_facts(path: Path, facts: OriginsFacts) -> None:
    body = {"schema": FACTS_SCHEMA, **facts.model_dump(mode="json")}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _clear_titles(data: dict[str, Any]) -> None:
    """Empty every title in a schema-1 body, which may hold an outsider's text (R5)."""
    for issue in data.get("issues") or []:
        issue["title"] = ""
        for pr in issue.get("closing_prs") or []:
            pr["title"] = ""
    for pr in data.get("prs") or []:
        pr["title"] = ""


def load_origins_facts(path: Path) -> OriginsFacts:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        schema = data.pop("schema", None) if isinstance(data, dict) else None
        if not isinstance(data, dict) or schema not in FACTS_READS:
            raise TriageError(f"{path}: not origins facts of schema {FACTS_SCHEMA}")
        if schema == 1:
            _clear_titles(data)
        return OriginsFacts.model_validate(data)
    except (OSError, ValueError) as exc:
        raise TriageError(f"{path}: cannot read origins facts: {exc}") from exc
    except ValidationError as exc:
        raise TriageError(f"{path}: invalid origins facts: {exc}") from exc


def load_scope_origins_facts(path: Path, scope: Scope) -> OriginsFacts:
    """`load_origins_facts`, refusing facts collected for any scope but *scope* (gh#886).

    `scope` is the target as collect recorded it; repo names are case-insensitive."""
    facts = load_origins_facts(path)
    if facts.scope.lower() != scope.target.lower():
        raise TriageError(
            f"{path}: these origins facts are for {facts.scope}, not {scope.target}; "
            "collect this scope, or point --dir at its own state directory"
        )
    return facts


# ------------------------------------------------------- classification


class Origin(_Strict):
    category: Category
    source: Source
    pr: str | None = None
    severity: Severity
    reason: str = Field(min_length=1)
    evidence: str | None = None
    # Schema 2 (triage-pages-goal R10): optional on both schemas, like `kind` on judgements.
    duplicate_of: str | None = None
    fixed_by: str | None = None
    introduced_in: str | None = None

    @model_validator(mode="after")
    def _regression_names_its_pr(self) -> Origin:
        if self.category == "regression" and not self.pr:
            raise ValueError("a regression must name the PR that broke it (`pr:`)")
        return self

    @model_validator(mode="after")
    def _duplicate_and_introduced_fit_the_category(self) -> Origin:
        if self.duplicate_of and self.category != "duplicate":
            raise ValueError("`duplicate_of` needs `category: duplicate`")
        if self.introduced_in and self.category == "regression":
            raise ValueError(
                "`introduced_in` is refused on a regression: its `pr:` already names the PR"
            )
        return self

    @field_validator("duplicate_of")
    @classmethod
    def _normalise_duplicate_of(cls, v: str | None) -> str | None:
        # Held to the key grammar like `Judgement.duplicate_of` (review p3-r1).
        if v and not KEY_RE.match(v):
            raise ValueError(f"`duplicate_of` {v!r} is not an issue key (`<repo>#<number>`)")
        return normalize_key(v) if v else v


class Cause(_Strict):
    title: str = Field(min_length=1)
    categories: list[Category] = []
    batches: list[str] = []
    process_change: str = ""


class Origins(_Strict):
    issues: dict[str, Origin] = {}
    causes: list[Cause] = []
    # Schema 3 (2026-12-batch-origins-freshness R1): when whoever classifies last did so,
    # as `ranked_at` in judgements.yaml. Optional on every schema; fr never writes it.
    classified_at: date | None = None

    @field_validator("classified_at", mode="before")
    @classmethod
    def _a_day(cls, v: object) -> object:
        if v is not None and (v := parse_day(raw := v)) is None:
            raise ValueError(f"`classified_at` must be a date YYYY-MM-DD, got {raw!r}")
        return v

    @model_validator(mode="after")
    def _no_entry_duplicates_itself(self) -> Origins:
        selves = sorted(k for k, o in self.issues.items() if o.duplicate_of == normalize_key(k))
        if selves:
            raise ValueError(f"`duplicate_of` names the issue itself: {', '.join(selves)}")
        return self


def load_origins(path: Path) -> Origins:
    """`origins.yaml`; absent is an empty classification, a bad one is refused with *path*."""
    if not path.exists():
        return Origins()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError, yaml.YAMLError) as exc:
        # ValueError: text that is not UTF-8, or an unquoted date YAML refuses (2026-13-40)
        raise TriageError(f"{path}: cannot read origins: {exc}") from exc
    if not isinstance(data, dict) or data.pop("schema", None) not in CLASSIFICATION_READS:
        raise TriageError(f"{path}: origins.yaml needs `schema: 1`, `schema: 2` or `schema: 3`")
    try:
        origins = Origins.model_validate(data)
    except ValidationError as exc:
        raise TriageError(f"{path}: invalid origins: {exc}") from exc
    return origins.model_copy(
        update={"issues": {normalize_key(k): v for k, v in origins.issues.items()}}
    )


class OriginsCheck(_Strict):
    unclassified: list[OriginIssue]
    unknown: list[str]
    # Issues whose `duplicate_of` names an issue the facts do not hold (outside the window).
    duplicate_outside: list[str] = []


def check_origins(facts: OriginsFacts, origins: Origins) -> OriginsCheck:
    """Facts with no classification, and classifications the facts do not hold."""
    held = {i.key for i in facts.issues}
    return OriginsCheck(
        unclassified=[i for i in facts.issues if i.key not in origins.issues],
        unknown=sorted(k for k in origins.issues if k not in held),
        duplicate_outside=sorted(
            k
            for k, o in origins.issues.items()
            if k in held and o.duplicate_of and o.duplicate_of not in held
        ),
    )


# ------------------------------------------------------ coverage (R3-R7)


@dataclass(frozen=True)
class ForgeGap:
    """Why the scope's `facts.json` answers nothing (2026-12-batch-origins-freshness R2, R4):
    there is none, it cannot be read, or it is another scope's. *detail* is the reader's own
    message, which the command and the page's notes give; *again* is whether collecting again
    can help (not when a newer fr wrote the file)."""

    reason: Literal["missing", "unreadable", "another scope"]
    detail: str = ""
    again: bool = True

    @property
    def source(self) -> str | None:
        """The text after `forge facts` on the source line: None (`never`) or the reason."""
        return {"missing": None, "unreadable": "unreadable"}.get(self.reason, "for another scope")

    @property
    def why(self) -> str:
        """Why the issues not collected yet cannot be known, as one sentence."""
        return {
            "missing": "this scope has no forge facts (facts.json)",
            "unreadable": "the forge facts (facts.json) cannot be read",
        }.get(self.reason, "the forge facts (facts.json) are for another scope")


ForgeRead = Facts | ForgeGap
"""The scope's forge facts, or why there are none to read."""


@dataclass(frozen=True)
class Later:
    """The issues not collected yet (R4): *issues*, newest first, and *unknown*, why their
    number cannot be given (None when it can). With *unknown* set, *issues* still holds what
    an earlier `facts.json` found."""

    issues: tuple[Issue, ...] = ()
    unknown: str | None = None
    again: bool = True
    """Whether reading the forge facts again can give the number: no option raises a limit."""

    @property
    def count(self) -> int | None:
        return None if self.unknown else len(self.issues)


def _unread_part(forge: Facts, since: date) -> Later:
    """What *forge* may miss since *since*, as a `Later` with no issues: a repo collect
    skipped, or a list of repos or issues that stopped at its limit short of *since*."""
    skipped = sorted({f"{s.repo} ({s.reason})" for s in forge.skipped})
    if skipped:
        return Later(
            unknown=f"the forge facts could not read {', '.join(skipped)}, so newer issues "
            "there cannot be known"
        )
    for cut in forge.warnings:
        if cut.source == "repos" or (
            cut.source == "issues" and not _reaches(forge, cut.target, cut.limit, since)
        ):
            return Later(unknown=cut.describe(cut.target), again=False)
    return Later()


def _reaches(forge: Facts, repo: str, limit: int, since: date) -> bool:
    """Whether *repo*'s issue list, cut at *limit*, still goes back past *since*. It lists the
    newest open issues first, so the open issue at the limit is its last or an older one."""
    opened = sorted(
        (
            at.astimezone(UTC).date()
            for i in forge.issues
            if i.repo.lower() == repo.lower() and i.state == "open"
            and (at := parse_aware(i.created_at)) is not None
        ),
        reverse=True,
    )  # fmt: skip
    return len(opened) >= limit and opened[limit - 1] < since


def later_issues(facts: OriginsFacts, forge: ForgeRead) -> Later:
    """Every issue of *forge* that *facts* do not hold and that was created on or after the
    window's start, or has no readable creation date (R4). Pure."""
    if isinstance(forge, ForgeGap):
        return Later(unknown=forge.why, again=forge.again)
    since = date.fromisoformat(facts.since)
    held = {i.key for i in facts.issues}
    found: list[tuple[datetime | None, Issue]] = []
    for issue in forge.issues:
        created = parse_aware(issue.created_at)
        if issue.key in held or (created is not None and created.astimezone(UTC).date() < since):
            continue
        found.append((created, issue))
    found.sort(key=lambda p: (p[0] is None, -(p[0].timestamp() if p[0] else 0), p[1].key))
    issues = tuple(i for _, i in found)
    forge_at, defect_at = parse_aware(forge.collected_at), parse_aware(facts.collected_at)
    if forge_at is None or defect_at is None:
        return Later(
            issues, "the collect times cannot be compared, so newer issues cannot be known"
        )
    if forge_at < defect_at:
        return Later(
            issues,
            "the forge facts were collected before the defect facts, so newer issues cannot "
            "be known",
        )
    return replace(_unread_part(forge, since), issues=issues)


# --------------------------------------------------------------- rollups


class FixTime(_Strict):
    """Time to fix for one category; `median` is None when no close was completed."""

    category: str
    median: float | None
    open: int
    not_planned: int
    unknown: int


def day_buckets(facts: OriginsFacts) -> list[tuple[str, int]]:
    """Filings per UTC day from `since` to the last filing, empty days included (a real 0)."""
    if not facts.issues:
        return []
    per = Counter(_parse_time(i.created_at).date().isoformat() for i in facts.issues)
    day = date.fromisoformat(facts.since)
    last = max(date.fromisoformat(d) for d in per)
    days: list[tuple[str, int]] = []
    while day <= last:
        days.append((day.isoformat(), per.get(day.isoformat(), 0)))
        day += timedelta(days=1)
    return days


def fix_times(facts: OriginsFacts, origins: Origins) -> list[FixTime]:
    rows: list[FixTime] = []
    for cat in CATEGORIES:
        issues = [i for i in facts.issues if (o := origins.issues.get(i.key)) and o.category == cat]
        done = [
            i.hours_to_close
            for i in issues
            if i.reason == "completed" and i.hours_to_close is not None
        ]
        rows.append(
            FixTime(
                category=cat,
                median=statistics.median(done) if done else None,
                open=sum(1 for i in issues if i.state == "open"),
                not_planned=sum(1 for i in issues if i.reason == "not_planned"),
                unknown=sum(1 for i in issues if i.state == "closed" and i.reason is None),
            )
        )
    return rows


def leaderboard(
    facts: OriginsFacts, origins: Origins, category: str
) -> tuple[list[tuple[str, int]], int]:
    """`(pr, issues)` most first for *category*, and how many named no PR."""
    prs: Counter[str] = Counter()
    unnamed = 0
    for i in facts.issues:
        o = origins.issues.get(i.key)
        if o is None or o.category != category:
            continue
        if o.pr:
            prs[o.pr] += 1
        else:
            unnamed += 1
    return sorted(prs.items(), key=lambda kv: (-kv[1], kv[0])), unnamed


# ---------------------------------------------------------------- render

CSS = (
    REPORT_CSS
    + """
.lede { font-size: .9rem; }
table { min-width: 760px; }
td.wrap, th.wrap { overflow-wrap: break-word; min-width: 180px; }
.cause { background: var(--surface); border: 1px solid var(--line); border-radius: 8px;
  padding: 10px 14px; margin: 10px 0; }
.cause h3 { margin: 0 0 4px; }
.unresolved { color: var(--sev-1); font-family: var(--mono); }
.sev-high { color: var(--sev-1); } .sev-med { color: var(--sev-2); }
.sev-low { color: var(--muted); }
#coverage h3 { margin: 18px 0 6px; }
#coverage ul.cards { list-style: none; padding: 0; margin: 0 0 6px; }
#coverage ul.cards li { padding: 5px 0; border-bottom: 1px solid var(--line);
  overflow-wrap: anywhere; }
#coverage ol.steps { padding-left: 1.4em; margin: 0 0 8px; }
#coverage ol.steps li { margin: 6px 0; }
#coverage code.cmd { display: block; margin-top: 4px; padding: 6px 10px; white-space: pre-wrap;
  overflow-wrap: anywhere; background: var(--surface); border: 1px solid var(--line);
  border-radius: 6px; }
"""
    + FILTER_CSS
)

# Origins' own listener (spec 2026-12-batch-triage-interactions R15): each group fold of "Every
# issue" counts the rows the filter bar shows. A constant: no page text reaches it.
GROUP_COUNT_SCRIPT = """
(function () {
  document.addEventListener("fr:filtered", function () {
    Array.prototype.forEach.call(document.querySelectorAll("#issue-table details.fold"),
      function (fold) {
        var shown = 0;
        Array.prototype.forEach.call(fold.querySelectorAll("tr[data-item]"), function (row) {
          if (!row.hidden) { shown += 1; }
        });
        var count = fold.querySelector("summary .count");
        if (count) { count.textContent = String(shown); }
      });
  });
})();
"""

ORIGINS_DIMS = (
    Dimension("state", "State", (("open", "open"), ("closed", "closed"))),
    Dimension("category", "Category", tuple((c, c) for c in (*CATEGORIES, "unclassified"))),
)
"""The Origins page's filters (R15): an issue's state and its category."""

_PR_REF = re.compile(r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(\d+)$")


def _hours(h: float | None) -> str:
    return DASH if h is None else f"{h:.1f} h"


def _pr_link(pr: str | None, linker: Linker) -> str:
    """A PR reference as a link when the Linker knows where it is (R11), else escaped text."""
    if not pr:
        return DASH
    m = _PR_REF.match(pr)
    href = linker.href(m.group(1), int(m.group(2))) if m else None
    if href is None:
        return esc(pr)
    return f'<a href="{esc(href)}" rel="noopener noreferrer">{esc(pr)}</a>'


def _counts(facts: OriginsFacts, origins: Origins) -> str:
    classified = [o for i in facts.issues if (o := origins.issues.get(i.key))]
    total = len(classified)
    cats: Counter[str] = Counter(o.category for o in classified)
    srcs: Counter[str] = Counter(o.source for o in classified)
    cat_chips = "".join(
        f'<span class="chip">{c} <b data-category-count="{c}">{cats[c]}</b> '
        f'<span data-category-share="{c}">{esc(share(cats[c], total))}</span></span>'
        for c in CATEGORIES
    )
    src_chips = "".join(
        f'<span class="chip">{s} <b data-source-count="{s}">{srcs[s]}</b> '
        f'<span data-source-share="{s}">{esc(share(srcs[s], total))}</span></span>'
        for s in SOURCES
    )
    return (
        '<section id="origin-counts"><h2>Where the issues came from</h2>'
        f'<p class="lede">{plural(total, "classified issue")} of {len(facts.issues)} filed '
        "(shares are of the classified ones).</p>"
        f'<div class="chips" aria-label="By category">{cat_chips}</div>'
        f'<div class="chips" aria-label="By source">{src_chips}</div></section>'
    )


MIN_CHART_W = 280
LABEL_W, LABEL_GAP = 30, 6  # a "09-01" label at 10px monospace, and the air between two


def _chart(facts: OriginsFacts) -> str:
    days = day_buckets(facts)
    head = '<section id="filings-per-day"><h2>Filings per day</h2>'
    if not days:
        return head + f'<p class="lede">{DASH} no issues were filed in the window.</p></section>'
    slot, width, plot, pad = 28, 20, 100.0, 8
    peak = max(c for _, c in days)
    # Drawn at natural size: one 28px slot per day, never scaled to the container. A label
    # is five 10px monospace glyphs (about 30px), so label every Nth day, N fixed by the
    # slot and the label width, not by how many days there are.
    step = math.ceil((LABEL_W + LABEL_GAP) / slot)
    total_w = max(MIN_CHART_W, slot * len(days) + 2 * pad)
    parts = [
        f'<div class="scroll"><svg class="chart" width="{total_w}" height="150" '
        f'viewBox="0 0 {total_w} 150" style="max-width:{total_w}px" role="img" '
        f'aria-label="Issues filed per day, {days[0][0]} to {days[-1][0]}">',
        f'<line x1="0" y1="124" x2="{total_w}" y2="124" style="stroke:var(--line)"/>',
    ]
    for pos, (day, count) in enumerate(days):
        h = plot * count / peak if peak else 0.0
        x = pad + pos * slot
        parts.append(
            f'<rect class="bar-rect" style="fill:var(--accent)" data-day="{day}" '
            f'data-count="{count}" x="{x}" '
            f'y="{124 - h:.2f}" width="{width}" height="{h:.2f}">'
            f"<title>{day}: {plural(count, 'issue')}</title></rect>"
            f'<text style="fill:var(--muted)" x="{x + width / 2}" y="{118 - h:.2f}" '
            f'text-anchor="middle">{count}</text>'
        )
        if pos % step == 0:
            parts.append(
                f'<text style="fill:var(--muted)" x="{x + width / 2}" y="140" '
                f'text-anchor="middle">{day[5:]}</text>'
            )
    parts.append("</svg></div>")
    return head + "".join(parts) + "</section>"


def _time_to_fix(facts: OriginsFacts, origins: Origins) -> str:
    rows = "".join(
        f'<tr data-ttf="{f.category}"><td>{f.category}</td><td class="n">{_hours(f.median)}</td>'
        f'<td class="n">{f.open}</td><td class="n">{f.not_planned}</td>'
        f'<td class="n">{f.unknown}</td></tr>'
        for f in fix_times(facts, origins)
    )
    return (
        '<section id="time-to-fix"><h2>Median hours to fix</h2>'
        '<p class="lede">Completed closes only. Open issues and closes as not planned are '
        f"counted apart; {DASH} means no completed close.</p>"
        '<div class="scroll"><table><thead><tr><th>Category</th><th class="n">Median</th>'
        '<th class="n">Open</th><th class="n">Not planned</th>'
        f'<th class="n">Closed, no reason</th></tr></thead><tbody>{rows}</tbody></table></div>'
        "</section>"
    )


def _naming(facts: OriginsFacts, origins: Origins, category: str, linker: Linker) -> dict[str, str]:
    """Per PR reference, a plain `details` of the *category* issues that name it, each linked.
    Its id, from the category and the reference, is the one the history entry keeps it open
    by (spec 2026-12-batch-triage-interactions R9)."""
    named: dict[str, list[OriginIssue]] = {}
    for i in facts.issues:
        o = origins.issues.get(i.key)
        if o is not None and o.category == category and o.pr:
            named.setdefault(o.pr, []).append(i)
    return {
        pr: f'<details id="{esc(urllib.parse.quote(f"named-{category}-{pr}", safe="-_."))}">'
        f"<summary>{len(issues)}</summary><ul>"
        + "".join(f"<li>{linker.key_link(i.key)} {issue_title(i.title)}</li>" for i in issues)
        + "</ul></details>"
        for pr, issues in named.items()
    }


def _leaderboards(facts: OriginsFacts, origins: Origins, linker: Linker) -> str:
    collected = {f"{p.repo.lower()}#{p.number}": p for p in facts.prs}
    boards = []
    for cat in LEADERBOARDS:
        ranked, unnamed = leaderboard(facts, origins, cat)
        issues = _naming(facts, origins, cat, linker)
        rows = []
        for pr, n in ranked:
            merged = collected.get(pr.lower())
            title = (
                issue_title(merged.title) if merged else '<span class="lede">not collected</span>'
            )
            when = esc(stamp_text(merged.merged_at)) if merged else DASH
            rows.append(
                f'<tr data-pr="{esc(pr)}" data-n="{n}"><td>{_pr_link(pr, linker)}</td>'
                f'<td class="wrap">{title}</td><td>{when}</td>'
                f'<td class="wrap">{issues[pr]}</td></tr>'
            )
        body = "".join(rows)
        if not body:
            body = f'<tr><td colspan="4">{DASH} no PR named</td></tr>'
        note = f'<p class="lede">{plural(unnamed, "issue")} named no PR.</p>' if unnamed else ""
        boards.append(
            f'<div data-board="{cat}"><h3>{cat}: PRs that produced them</h3>'
            f'<div class="scroll"><table><thead><tr><th>PR</th><th class="wrap">Title</th>'
            f'<th>Merged</th><th class="wrap">Issues</th></tr>'
            f"</thead><tbody>{body}</tbody></table></div>{note}</div>"
        )
    return (
        '<section id="pr-leaderboards"><h2>Which PRs left work behind</h2>'
        + "".join(boards)
        + "</section>"
    )


def _original_link(
    issue: OriginIssue, target: str, held: Mapping[str, OriginIssue], linker: Linker
) -> str:
    """The duplicate's original: its table row when in the window, else (same repo) the
    duplicate's own url with the number replaced, through the *linker*, else the key as
    plain text."""
    if target in held:
        frag = urllib.parse.quote(f"origin-{target}", safe="-_.")
        return f'<a href="#{frag}">{esc(target)}</a>'
    name, _, number = target.rpartition("#")
    if (
        number.isdigit()
        and name == issue.repo.split("/", 1)[1].lower()
        and issue.url.startswith("https://")
    ):
        return linker.key_link(target, url=f"{issue.url.rsplit('/', 1)[0]}/{number}")
    return esc(target)


def _related_pr(o: Origin | None, linker: Linker) -> str:
    if o is None:
        return DASH
    lines = [_pr_link(o.pr, linker)] if o.pr or not (o.introduced_in or o.fixed_by) else []
    if o.introduced_in:
        lines.append(f"introduced in {_pr_link(o.introduced_in, linker)}")
    if o.fixed_by:
        lines.append(f"fixed by {_pr_link(o.fixed_by, linker)}")
    return "<br>".join(lines)


ISSUE_HEAD = (
    '<thead><tr><th>Issue</th><th class="wrap">Title</th><th>Category</th><th>Source</th>'
    '<th>Severity</th><th>Related PR</th><th>Ended</th><th class="wrap">Why</th></tr></thead>'
)
# Shown by the filter bar when it hides every row of a group; absent from the count.
NONE_ROW = '<tr class="none" data-f-empty hidden><td colspan="8">No issue.</td></tr>'


def _closing_link(pr: ClosingPr, linker: Linker) -> str:
    """`#n` of a closing PR, linked when the Linker knows where it is (https only)."""
    href = linker.href(pr.repo, pr.number)
    if href is None:
        return f"#{pr.number}"
    return f'<a href="{esc(href)}" rel="noopener noreferrer">#{pr.number}</a>'


def _closed_text(i: OriginIssue) -> str:
    return (
        f"closed {i.reason or DASH} in {_hours(i.hours_to_close)}"
        if i.state == "closed"
        else "open"
    )


def origin_record(
    i: OriginIssue,
    o: Origin | None,
    held: Mapping[str, OriginIssue],
    linker: Linker,
    *,
    collected_at: str,
    classified_at: date | None,
    issues_link: bool,
) -> str:
    """Issue *i* as Origins shows it in the inspector (spec 2026-12-batch-triage-interactions
    R5): key, title, state, dates, labels and closing pull requests, read from the defect
    facts of *collected_at*, and its classification *o* with source, severity, reason and
    evidence, whose source `origins.yaml` dates *classified_at*. *issues_link* adds the link
    to the same issue on Issues."""
    rows = [("State", esc(_closed_text(i))), ("Filed", esc(i.created_at[:10]))]
    if i.closed_at:
        rows.append(("Closed", esc(i.closed_at[:10])))
    if o is not None:
        category: str = o.category
        if o.duplicate_of:
            category = f"{category} of {_original_link(i, o.duplicate_of, held, linker)}"
        rows += [("Category", category), ("Found by", o.source), ("Severity", o.severity)]
        if o.pr or o.introduced_in or o.fixed_by:
            rows.append(("Related PR", _related_pr(o, linker)))
    else:
        rows.append(("Category", "unclassified"))
    if i.closing_prs:
        rows.append(("Closed by", ", ".join(_closing_link(p, linker) for p in i.closing_prs)))
    sources = [("defect facts", collected_at)]
    body = []
    if i.labels:
        body.append(f"<p>Labels: {', '.join(esc(label) for label in i.labels)}</p>")
    if o is not None:
        sources.append(("classification", str(classified_at or "")))
        body.append(f'<p class="reason">{esc(o.reason)}</p>')
        if o.evidence:
            body.append(f'<p class="evidence"><small>{esc(o.evidence)}</small></p>')
    return record(
        i.key, i.title, i.url, rows=rows, parts=body, sources=sources, issues_link=issues_link
    )


def origin_records(
    facts: OriginsFacts,
    origins: Origins,
    *,
    forge: ForgeRead,
    judgements: Judgements | None,
    link_issues: bool,
) -> tuple[Linker, Records]:
    """The Linker and the records of the Origins page (R5): every issue of the defect facts,
    from them, linked to Issues when *link_issues* (the page is there) and the *forge* facts
    hold it; and every issue only the forge facts hold (Coverage's, not collected yet), as the
    other pages show it, from the forge facts and the ranking."""
    held = {i.key: i for i in facts.issues}
    builders: dict[str, Callable[[bool], str]] = {}
    if isinstance(forge, Facts):
        _, others = forge_records(
            forge, judgements or Judgements(schema=1), issues_link=link_issues
        )
        builders.update(others.builders)
    known = frozenset(builders)
    linker = Linker.from_origins(facts).inspecting([*builders, *held])

    def build(i: OriginIssue) -> Callable[[bool], str]:
        return lambda _in_row: origin_record(
            i, origins.issues.get(i.key), held, linker, collected_at=facts.collected_at,
            classified_at=origins.classified_at,
            issues_link=link_issues and normalize_key(i.key) in known,
        )  # fmt: skip

    builders.update({normalize_key(i.key): build(i) for i in facts.issues})
    return linker, Records(builders)


def _issue_row(
    i: OriginIssue, o: Origin | None, held: Mapping[str, OriginIssue], linker: Linker
) -> str:
    cat = o.category if o else "unclassified"
    cat_cell: str = cat
    if o and o.duplicate_of:
        cat_cell = f"{cat} of {_original_link(i, o.duplicate_of, held, linker)}"
    closed = _closed_text(i)
    by = ", ".join(_closing_link(p, linker) for p in i.closing_prs)
    detail = (
        f"{esc(o.reason)}" + (f"<br><small>{esc(o.evidence)}</small>" if o.evidence else "")
        if o
        else DASH
    )
    item = item_attrs(i.key, f"{i.key} {i.title} {cat}", {"state": [i.state], "category": [cat]})
    return (
        f'<tr data-key="{esc(i.key)}" '
        f'id="origin-{esc(i.key)}" {item}>'
        f"<td>{linker.key_link(i.key, url=i.url)}</td>"
        f'<td class="wrap">{issue_title(i.title)}</td><td>{cat_cell}</td>'
        f"<td>{o.source if o else DASH}</td>"
        f'<td class="sev-{o.severity if o else "low"}">{o.severity if o else DASH}</td>'
        f"<td>{_related_pr(o, linker)}</td>"
        f'<td>{closed}{f" by {by}" if by else ""}</td><td class="wrap">{detail}</td></tr>'
    )


def _issue_table(facts: OriginsFacts, origins: Origins, linker: Linker) -> str:
    """ "Every issue" (R14): a plain section holding one closed fold per origin group, in
    `CATEGORIES` order and then unclassified, each with its count. The filter bar stands
    before it (spec 2026-12-batch-triage-interactions R15)."""
    held = {i.key: i for i in facts.issues}
    groups: dict[str, list[str]] = {c: [] for c in (*CATEGORIES, "unclassified")}
    keys: dict[str, list[str]] = {c: [] for c in groups}
    for i in facts.issues:
        o = origins.issues.get(i.key)
        groups[o.category if o else "unclassified"].append(_issue_row(i, o, held, linker))
        keys[o.category if o else "unclassified"].append(i.key)
    folds = "".join(
        fold(
            f"issue-group-{cat}",
            cat,
            len(rows),
            (
                f'<div class="scroll"><table>{ISSUE_HEAD}'
                f"<tbody>{''.join(rows)}{NONE_ROW}</tbody></table></div>"
                if rows
                else '<p class="lede">No issue.</p>'
            ),
            items=keys[cat],
        )
        for cat, rows in groups.items()
    )
    return f'<section id="issue-table"><h2>Every issue</h2>{folds}</section>'


def _batch_ref(batch_id: str, titles: Mapping[str, str]) -> str:
    if batch_id in titles:
        frag = urllib.parse.quote(f"batch-{batch_id}", safe="-_.")
        href = f"{page('overview').file}#{frag}"
        return f'<a href="{href}">{esc(batch_id)}</a> {esc(titles[batch_id])}'
    return (
        f'<span class="unresolved" title="no such batch in judgements.yaml">'
        f"{esc(batch_id)}</span> (unresolved: no such batch in judgements.yaml)"
    )


def _conclusion(facts: OriginsFacts, origins: Origins, titles: Mapping[str, str]) -> str:
    cats: Counter[str] = Counter(
        o.category for i in facts.issues if (o := origins.issues.get(i.key))
    )
    cards = []
    for cause in origins.causes:
        n = sum(cats[c] for c in set(cause.categories))
        covers = ", ".join(cause.categories) or DASH
        batches = (
            "<ul>" + "".join(f"<li>{_batch_ref(b, titles)}</li>" for b in cause.batches) + "</ul>"
            if cause.batches
            else "<p>Addressed by: no batch yet.</p>"
        )
        change = (
            f"<p><b>Process change:</b> {esc(cause.process_change)}</p>"
            if cause.process_change
            else ""
        )
        cards.append(
            f'<article class="cause"><h3>{esc(cause.title)}</h3>'
            f'<p class="lede">{esc(covers)}: {plural(n, "issue")}</p>{change}{batches}</article>'
        )
    covered = {c for cause in origins.causes for c in cause.categories}
    loose = [c for c in CATEGORIES if cats[c] and c not in covered]
    tail = (
        f'<p class="lede">No cause names: {esc(", ".join(loose))}.</p>'
        if origins.causes and loose
        else ""
    )
    body = "".join(cards) or (
        f'<p class="lede">{DASH} no causes recorded yet: add `causes:` to origins.yaml.</p>'
    )
    return (
        '<section id="conclusion"><h2>Conclusion: causes and the batches that address them</h2>'
        f"{body}{tail}</section>"
    )


COVERAGE_SHOWN = 10
"""Rows each Coverage list shows before its "Show all" (R5)."""


def _coverage_row(i: OriginIssue | Issue, linker: Linker) -> str:
    """One issue of a Coverage list: its key (opening it in the inspector), title and filing
    day."""
    moment = parse_aware(i.created_at)
    filed = moment.astimezone(UTC).date().isoformat() if moment else DASH
    return (
        f'<li data-key="{esc(i.key)}">{linker.key_link(i.key, url=i.url)} '
        f'<span class="title">{issue_title(i.title)}</span> '
        f'<span class="quiet">filed {filed}</span></li>'
    )


def forge_command(scope_args: Sequence[str]) -> str:
    """The command that reads the scope's forge facts again, quoted for a shell: the remedy
    when the issues not collected yet cannot be known."""
    return shlex.join(["fr", "triage", "collect", *scope_args])


def refresh_commands(scope_args: Sequence[str], since: str) -> tuple[str, str, str]:
    """The three commands of the refresh path (R6) for the scope *scope_args* name: collect
    for the window starting *since*, check, render; each quoted for a shell."""
    words = ["fr", "triage", "origins"]
    return (
        shlex.join([*words, "collect", *scope_args, "--since", since]),
        shlex.join([*words, "check", *scope_args]),
        shlex.join([*words, "render", *scope_args]),
    )


def _not_collected(later: Later, since: str, scope_args: Sequence[str], linker: Linker) -> str:
    """The issues not collected yet (R4): the list, or that there is none, or why it cannot be
    known with what the forge facts do hold."""
    rows = [_coverage_row(i, linker) for i in later.issues]
    listed = show_all(rows, COVERAGE_SHOWN, "coverage-later-all") if rows else ""
    limits = "The forge facts hold open and judged issues only, so there can be more."
    if later.unknown is None:
        says = (
            f"In the forge facts, filed on or after {esc(since)}, and not in the defect facts."
            if rows
            else "None: the defect facts hold every issue of the forge facts filed on or after "
            f"{esc(since)}."
        )
        return f'<p class="lede">{says} {limits}</p>{listed}'
    out = f'<p class="lede" data-unknown>{DASH} Not known: {esc(later.unknown)}.</p>'
    if later.again:
        out += (
            '<p class="lede">To read the forge facts again:</p>'
            f'<code class="cmd forge">{esc(forge_command(scope_args))}</code>'
        )
    if rows:
        out += (
            f'<p class="lede">What the forge facts hold, filed on or after {esc(since)} and not '
            f"in the defect facts:</p>{listed}"
        )
    return out


def _refresh_steps(scope_args: Sequence[str], since: str) -> str:
    """The refresh path (R6): collect, classify, render, each with its command."""
    collect, check, render = refresh_commands(scope_args, since)
    return (
        '<ol class="steps">'
        f"<li><b>Collect</b> the issues filed since {esc(since)}: "
        f'<code class="cmd">{esc(collect)}</code> If it refuses the window, raise the limit '
        "it names.</li>"
        f'<li><b>Classify</b>: <code class="cmd">{esc(check)}</code> lists what is not '
        "classified; the fr-origins skill fills <code>origins.yaml</code> and sets "
        "<code>classified_at</code>.</li>"
        f'<li><b>Render</b>: <code class="cmd">{esc(render)}</code></li></ol>'
        '<p class="lede">Rendering only redraws this page from the files it reads: it neither '
        "collects nor classifies.</p>"
    )


def _coverage(
    facts: OriginsFacts,
    unclassified: Sequence[OriginIssue],
    later: Later,
    scope_args: Sequence[str],
    linker: Linker,
) -> str:
    """Coverage (R3-R6): classified, unclassified and not collected yet apart, the last two
    listed, and the commands that refresh the page."""
    total, loose = len(facts.issues), len(unclassified)
    figure = DASH if later.count is None else str(later.count)
    chips = (
        f'<span class="chip">classified <b data-coverage="classified">{total - loose}</b> of '
        f'{total} (<span data-coverage="share">{esc(share(total - loose, total))}</span>)</span>'
        f'<span class="chip">unclassified <b data-coverage="unclassified">{loose}</b></span>'
        f'<span class="chip">not collected yet <b data-coverage="not-collected">{figure}</b>'
        "</span>"
    )
    left = [_coverage_row(i, linker) for i in unclassified]
    none_left = "every collected issue is classified" if total else "no issue was collected"
    listed = (
        show_all(left, COVERAGE_SHOWN, "coverage-unclassified-all")
        if left
        else f'<p class="lede">None: {none_left}.</p>'
    )
    return (
        '<section id="coverage"><h2>Coverage</h2>'
        f'<div class="chips" aria-label="Coverage">{chips}</div>'
        f"<h3>Not collected yet</h3>{_not_collected(later, facts.since, scope_args, linker)}"
        f"<h3>Unclassified</h3>{listed}"
        f"<h3>To refresh</h3>{_refresh_steps(scope_args, facts.since)}</section>"
    )


def render_origins(
    facts: OriginsFacts,
    origins: Origins,
    judgements: Judgements | None = None,
    resolved: Resolved | None = None,
    notes: Sequence[str] = (),
    present: Sequence[str] = ("origins",),
    *,
    scope: str,
    forge: ForgeRead,
    scope_args: Sequence[str],
    rendered_at: datetime | None = None,
) -> str:
    """The defect-origins page: same inputs, same bytes. The generated sections (R7) and the
    authored fragments in the order *resolved* (the manifest) gives; with none, the default
    order and no fragments. *scope* is the scope's name (`Scope.name`), as every other page's
    facts record it; the origins facts record its target. *forge* is the scope's forge facts
    or why there are none: Coverage and the source line read them, and an issue only they
    hold opens from them (`origin_records`); *scope_args* are the scope options the refresh
    commands carry."""
    titles = {b.id: b.title for b in judgements.batches} if judgements else {}
    missing = check_origins(facts, origins)
    later = later_issues(facts, forge)
    linker, records = origin_records(
        facts, origins, forge=forge, judgements=judgements, link_issues="issues" in present
    )
    resolved = resolved or Resolved(order=[Entry(g) for g in GENERATED])
    generated, acted = noting(
        {
            "coverage": lambda: _coverage(facts, missing.unclassified, later, scope_args, linker),
            "origin-counts": lambda: _counts(facts, origins),
            "conclusion": lambda: _conclusion(facts, origins, titles),
            "filings-per-day": lambda: _chart(facts),
            "time-to-fix": lambda: _time_to_fix(facts, origins),
            "leaderboards": lambda: _leaderboards(facts, origins, linker),
            "issues": lambda: _issue_table(facts, origins, linker),
        },
        ("issues",),
    )
    body = splice(resolved, generated)
    bar = filter_bar(ORIGINS_DIMS, body="".join(acted), noun="issues")
    body = place(body, acted, bar)
    return page_shell(
        "origins",
        scope=scope,
        present=present,
        sources=[
            PageSource("defect facts", facts.collected_at),
            PageSource("classification", origins.classified_at),
            PageSource(
                "forge facts", forge.source if isinstance(forge, ForgeGap) else forge.collected_at
            ),
            PageSource("rendered", rendered_at),
        ],
        command="fr triage origins render",
        body="\n".join(body),
        counts=[
            (f"{noun(len(facts.issues), 'issue')} filed since {facts.since}", len(facts.issues)),
            ("unclassified", len(missing.unclassified)),
            ("not collected yet", later.count),
        ],
        notes=[*facts.warnings, *notes],
        css=CSS,
        script=(GROUP_COUNT_SCRIPT + FILTER_SCRIPT) if bar else "",
        records=records,
    )
