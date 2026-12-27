"""Forge facts and tag operations for the train release checker."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import NoReturn
from urllib.parse import quote, unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))

from forge_env import credential_free_env  # noqa: E402
from release_program import BOT_EMAIL, BOT_NAME, ReleaseError  # noqa: E402
from versions import FINAL_TAG_RE, Version  # noqa: E402

REMOTE = "origin"
BRANCH = "main"


def _run_gh(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], capture_output=True, text=True)


STATUS_SCHEMA = 1
STATUS_TOKEN_VAR = "FR_RELEASE_STATUS_TOKEN"
MERGED_PR_LIMIT = 1000
"""`gh pr list --limit`: a read that returns this many may be truncated, so it refuses."""
MERGED_PR_FIELDS = (
    "number,title,url,mergedAt,headRefName,headRefOid,labels,isCrossRepository,"
    "headRepositoryOwner,mergeCommit"
)


def _run_gh_read(args: list[str]) -> subprocess.CompletedProcess[str]:
    """A read-only `gh` call (the merged PRs and their labels). In release.yml it uses
    the workflow token (`FR_RELEASE_STATUS_TOKEN`, pull-requests read), not the app's."""
    env = dict(os.environ)
    if env.get(STATUS_TOKEN_VAR):
        env["GH_TOKEN"] = env[STATUS_TOKEN_VAR]
    return subprocess.run(["gh", *args], capture_output=True, text=True, env=env)


def _run_fr(
    repo: Path, args: list[str], run: Callable[..., subprocess.CompletedProcess[str]]
) -> subprocess.CompletedProcess[str]:
    """`fr <args>` in *repo*. fr only decides here: this module already read the forge, so fr
    runs with no forge credential (`credential_free_env`, plus an empty gh config dir so no
    stored login is readable either)."""
    with tempfile.TemporaryDirectory(prefix="fr-release-gh-") as gh_config:
        env = {**credential_free_env(), "GH_CONFIG_DIR": gh_config}
        return run(["uv", "run", "--locked", "fr", *args], cwd=repo, capture_output=True,
                   text=True, env=env)  # fmt: skip


def _run_release_decide(
    repo: Path, facts: Path, run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
) -> list[dict[str, object]]:
    """`fr release status --from-json FACTS --json`'s `waiting` (exit-gates R21), run by
    `_run_fr`. Any failure refuses: an empty answer would cut a final."""
    r = _run_fr(repo, ["release", "status", "--from-json", str(facts), "--json"], run)

    def refuse(why: str) -> NoReturn:
        raise ReleaseError(
            "`fr release status --from-json` failed, so what still waits on a post-merge "
            f"gate is unknown; refusing to choose between an RC and the final:\n{why}"
        )

    if r.returncode != 0:
        refuse((r.stderr or r.stdout).strip() or f"exit {r.returncode}")
    try:
        doc = json.loads(r.stdout)
    except json.JSONDecodeError as exc:
        refuse(f"not JSON: {exc}")
    if not isinstance(doc, dict) or doc.get("schema") != STATUS_SCHEMA:
        refuse(f"no schema-{STATUS_SCHEMA} document in {r.stdout.strip()[:200]!r}")
    waiting = doc.get("waiting")
    if not isinstance(waiting, list):
        refuse(f"no schema-{STATUS_SCHEMA} `waiting` list in {json.dumps(doc)[:200]!r}")
    return waiting


FRAGMENTS_SCHEMA = 1
"""`fr release fragments`' file and answer (`fr.commands.release_cmd.FRAGMENTS_SCHEMA`)."""


def _run_release_fragments(
    repo: Path, path: Path, run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
) -> list[dict[str, object]]:
    """`fr release fragments --from-json PATH`'s placed PRs, run by `_run_fr`: where `fr` stood
    for each (spec 2026-12-batch-release-fragment-pin R5). Any failure refuses."""
    r = _run_fr(repo, ["release", "fragments", "--from-json", str(path)], run)
    if r.returncode != 0:
        said = (r.stderr or r.stdout).strip() or f"exit {r.returncode}"
        raise ReleaseError(f"where fr stood for the merged PRs cannot be told: {said}")
    try:
        doc = json.loads(r.stdout)
    except json.JSONDecodeError as exc:
        raise ReleaseError(f"`fr release fragments` printed no JSON: {exc}") from None
    if not isinstance(doc, dict) or doc.get("schema") != FRAGMENTS_SCHEMA:
        raise ReleaseError(f"`fr release fragments` printed no schema-{FRAGMENTS_SCHEMA} answer")
    prs = doc.get("prs")
    if not isinstance(prs, list) or not all(isinstance(p, dict) for p in prs):
        raise ReleaseError("`fr release fragments` printed no list of PRs")
    return prs


@dataclass(frozen=True)
class Commands:
    """The checker's forge writes, forge reads and offline gate decision."""

    gh: Callable[[list[str]], subprocess.CompletedProcess[str]] = _run_gh
    gh_read: Callable[[list[str]], subprocess.CompletedProcess[str]] = _run_gh_read
    decide: Callable[[Path, Path], list[dict[str, object]]] = _run_release_decide
    place: Callable[[Path, Path], list[dict[str, object]]] = _run_release_fragments


# -- git ---------------------------------------------------------------------


# Authenticates ONE git command through gh's credential helper, which reads
# GH_TOKEN from this process's env. Nothing is persisted: checkout runs with
# persist-credentials: false, so no config file holds the token.
_PUSH_AUTH = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]


def _git(
    repo: Path, *args: str, check: bool = True, auth: bool = False
) -> subprocess.CompletedProcess[str]:
    cmd = ["git", *(_PUSH_AUTH if auth else []), *args]
    # Only an authenticated push reads the token (through gh's helper); every other git
    # command runs credential-free.
    env = None if auth else credential_free_env()
    r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise ReleaseError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r


def _out(repo: Path, *args: str) -> str:
    return _git(repo, *args).stdout


def _bot(*args: str) -> list[str]:
    return ["-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_EMAIL}", *args]


def _rev(repo: Path, ref: str) -> str:
    return _out(repo, "rev-parse", "--verify", f"{ref}^{{commit}}").strip()


def last_final(repo: Path) -> Version | None:
    """The highest final tag by version; an RC tag never counts."""
    tags = _out(repo, "tag", "--list", "v*").splitlines()
    return max((Version.from_tag(tag) for tag in tags if FINAL_TAG_RE.match(tag)), default=None)


_PR_SUBJECT_RE = re.compile(r"\(#(\d+)\)\s*$|^Merge pull request #(\d+)\b")


def landed_prs(repo: Path, cmds: Commands, slug: str, tag: Version) -> dict[int, tuple[str, str]]:
    """The PRs that landed after *tag*, each with the committer date and sha of its newest
    commit: for each commit of `git log --first-parent <tag>..HEAD`, the PRs the forge says it
    merged into main with it, or, when it names none, the one its subject does (a merge commit's
    `Merge pull request #N`, a squash's `(#N)`: a pushed landing it left closed unmerged).
    No commit is skipped by its author or subject (#2088). Only the first-parent line: a
    commit inside a merge-committed branch is not a landing (gh#1333). The driver's rule
    (`fr.triage.release_facts.release_inputs`), restated here because this script imports no
    fr; `merged_facts` also counts a listed PR merged off that line, which the driver cannot
    see, so the check refuses when that PR holds the final or changes the number. Raises
    `GateStateUnknownError` when the forge cannot say."""
    out = _out(
        repo, "log", "--first-parent", f"refs/tags/{tag.tag}..HEAD", "--format=%H%x00%cI%x00%s"
    )
    dates: dict[int, tuple[str, str]] = {}
    for line in out.splitlines():
        sha, date, subject = line.split("\x00", 2)
        try:
            pulls = _gh_json(cmds, ["api", f"repos/{slug}/commits/{sha}/pulls"])
            brought = [int(p["number"]) for p in pulls  # type: ignore[union-attr]
                       if p.get("merged_at") and p["base"]["ref"] == BRANCH]  # fmt: skip
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise GateStateUnknownError(
                f"the PR of commit {sha[:12]} could not be read: {exc}"
            ) from None
        named = _PR_SUBJECT_RE.search(subject)
        for number in brought or ([int(named.group(1) or named.group(2))] if named else []):
            dates.setdefault(number, (date, sha))  # newest first: keep it
    return dates


def _merge_commit(pr: dict[str, object]) -> str | None:
    merge = pr.get("mergeCommit")
    oid = merge.get("oid") if isinstance(merge, dict) else None
    return oid if isinstance(oid, str) and oid else None


_REASON_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
_REASON_URL_CREDS = re.compile(r"(?<=://)[^/\s@]+@")
_REASON_TOKENS = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{10,})"
)


def _safe_reason(text: object, limit: int = 300) -> str:
    """*text* on one line, with no control character, URL credential or token-shaped string,
    at most *limit* characters (security scan of lens l-errors-r1): `fr.reason_text`'s
    rule, restated here because this script imports no fr."""
    flat = " ".join(_REASON_CONTROL.sub(" ", str(text)).split())
    flat = _REASON_TOKENS.sub("***", _REASON_URL_CREDS.sub("***@", flat))
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


class GateStateUnknownError(Exception):
    """What waits on a post-merge gate cannot be known: a final cannot be confirmed. Its text
    is `_safe_reason`'s: it may carry git or gh output."""

    def __init__(self, message: object) -> None:
        super().__init__(_safe_reason(message))


def _closed_unmerged(cmds: Commands, number: int, date: str) -> dict[str, object] | str:
    """PR *number* as `gh pr list --state merged` would carry it, when the forge reports it
    CLOSED with no `mergedAt` (a push landing GitHub did not mark merged, gh#1705): dated by
    its first-parent commit, which `landingDated` says (`fr.release_fragments`: a release that
    names the PR as landed says where its fragment was read). Otherwise a short reason string,
    for the message that names the PR still missing."""
    r = cmds.gh_read(["pr", "view", str(number), "--json", MERGED_PR_FIELDS + ",state"])
    if r.returncode != 0:
        return f"gh pr view failed: {(r.stderr or r.stdout).strip()}"
    try:
        view = json.loads(r.stdout or "{}")
    except json.JSONDecodeError as exc:
        return f"gh pr view did not return JSON: {exc}"
    if not isinstance(view, dict):
        return "gh pr view did not return an object"
    if view.get("state") != "CLOSED":
        return f"state {view.get('state')}"
    if view.get("mergedAt"):
        return "state CLOSED but mergedAt set"
    view.pop("state")
    return {**view, "mergedAt": date, "landingDated": True}


OPS_PRE_PASS_LABELS = ("gate:ops-pre-passed", "fr-queue:release")
"""The `ops-pre` pass labels, the new one and the old alias (spec 2026-12-09-gates-and-queue
R29c), in `fr.labels.PRE_PASS_LABELS`' order."""
_OPS_PRE_MARKERS = ("<!-- fr:gate-pass ops-pre ", "<!-- fr-queue:release ")
_WRITE = ("admin", "maintain", "write")


def _gh_json(cmds: Commands, args: list[str]) -> object:
    r = cmds.gh_read(args)
    if r.returncode != 0:
        raise ValueError((r.stderr or r.stdout).strip()[:200])
    return json.loads(r.stdout or "null")


def _writes(cmds: Commands, slug: str, login: str, seen: dict[str, bool]) -> bool:
    """Whether *login* is no bot and holds write, maintain or admin on *slug*; a login the
    permission route does not know (404) holds none, as fr's clients read it."""
    if login not in seen:
        if not login or login.endswith("[bot]"):
            seen[login] = False
        else:
            r = cmds.gh_read(["api", f"repos/{slug}/collaborators/{login}/permission"])
            text = f"{r.stderr or ''} {r.stdout or ''}"
            gone = "http 404" in text.lower() or "not found" in text.lower()  # as fr's `_is_404`
            if r.returncode != 0 and gone:
                seen[login] = False
            else:
                if r.returncode != 0:
                    raise ValueError(text.strip()[:200])
                got = json.loads(r.stdout or "null")
                seen[login] = isinstance(got, dict) and got.get("permission") in _WRITE
    return seen[login]


_RUN = r"[A-Za-z0-9][A-Za-z0-9._-]*"
_DIGEST = r"[0-9a-f]{64}"
_OPS_PRE_MARKER_RE = re.compile(
    r"<!-- (?:fr:gate-pass ops-pre|fr-queue:release) head=(?P<head>[0-9a-f]+) "
    rf"patch-id=(?P<patch>[0-9a-f]*)(?: run=(?P<run>{_RUN}) obligations=(?P<digest>{_DIGEST}))?"
    r" -->"
)
# `fr.verification.lifecycle`'s grammar, read here independently (spec
# 2026-12-batch-workflow-solo §D): a schema-2 run's published obligations, and its qualified
# post-merge passes. `tests/unit/test_lifecycle_joins.py` holds both readers equal.
_OWED_RE = re.compile(
    rf"<!-- fr:obligations run=(?P<run>{_RUN}) digest=(?P<digest>{_DIGEST}) "
    r"pre=(?P<pre>yes|no) post=(?P<post>\S+) -->"
)
_QUALIFIED_PASS_RE = re.compile(
    rf"<!-- fr:gate-pass (?P<gate>\S+) walks=ran run=(?P<run>{_RUN}) "
    rf"landing=(?P<landing>[0-9a-f]{{7,64}}) obligations=(?P<digest>{_DIGEST}) -->"
)
_INSTANCE_RE = re.compile(r"(?:tester|ops-post)(?:@[a-z][a-z0-9-]{0,30})?")


def _first_line(comment: object) -> str:
    body = str(comment.get("body") or "") if isinstance(comment, dict) else ""
    return body.lstrip().split("\n", 1)[0].rstrip()


def _login(comment: object) -> str:
    user = comment.get("user") if isinstance(comment, dict) else None
    return str((user or {}).get("login") or "") if isinstance(user, dict) else ""


def lifecycle_read(
    cmds: Commands, slug: str, comments: list[object], seen: dict[str, bool]
) -> tuple[
    dict[str, tuple[str, bool, tuple[str, ...]]],
    set[tuple[str, str, str, str]],
    list[tuple[str, str, str | None, str | None]],
]:
    """`(owed, passes, releases)` of *comments* written by a write-access, non-bot account:
    run -> (digest, pre owed, post instances) from the latest obligations marker per run;
    the qualified passes as (instance, run, landing, digest); the release markers as (head,
    patch-id, run, digest), oldest first. A trusted obligations marker that does not parse,
    one naming a run and digest an earlier one named with other obligations, or a run whose
    markers name more than one digest raises `ValueError`: the obligations are unknown, never
    none (this reader cannot read a run's source, so it cannot tell a later delivery from a
    fabricated marker that owes less)."""
    owed: dict[str, tuple[str, bool, tuple[str, ...]]] = {}
    by_digest: dict[tuple[str, str], tuple[str, bool, tuple[str, ...]]] = {}
    passes: set[tuple[str, str, str, str]] = set()
    releases: list[tuple[str, str, str | None, str | None]] = []
    for c in comments:
        line = _first_line(c)
        o, p, r = _OWED_RE.fullmatch(line), _QUALIFIED_PASS_RE.fullmatch(line), None
        claims_owed = line.startswith("<!-- fr:obligations ")
        if o is None and p is None:
            r = _OPS_PRE_MARKER_RE.match(line)
        if (o is None and p is None and r is None and not claims_owed) or not _writes(
            cmds, slug, _login(c), seen
        ):
            continue
        post = () if o is None or o["post"] == "none" else tuple(o["post"].split(","))
        if claims_owed and (
            o is None
            or not all(_INSTANCE_RE.fullmatch(i) for i in post)
            or len(set(post)) != len(post)
        ):
            raise ValueError(f"an obligations marker cannot be read: {_safe_reason(line, 200)}")
        if o is not None:
            got = (o["digest"], o["pre"] == "yes", post)
            if by_digest.setdefault((o["run"], o["digest"]), got) != got:
                raise ValueError(
                    f"run {o['run']}'s obligations markers for one digest disagree: unknown"
                )
            owed.pop(o["run"], None)
            owed[o["run"]] = got
        if p is not None:
            passes.add((p["gate"], p["run"], p["landing"], p["digest"]))
        if r is not None:
            releases.append((r["head"], r["patch"], r["run"], r["digest"]))
    for run in owed:
        digests = [d for r_, d in by_digest if r_ == run]
        if len(digests) > 1:
            raise ValueError(
                f"run {run} published obligations under {len(digests)} digests: which is its "
                "delivery's cannot be told without its source: unknown"
            )
    return owed, passes, releases


def lifecycle_waits_of(
    owed: dict[str, tuple[str, bool, tuple[str, ...]]],
    passes: set[tuple[str, str, str, str]],
    landing: str,
) -> list[str]:
    """The post-merge instances a run's obligations still owe at *landing* with no qualified
    pass for that run and digest (`fr.verification.lifecycle.missing_post`)."""
    return sorted(
        {
            i
            for run, (digest, _, post) in owed.items()
            for i in post
            if (i, run, landing, digest) not in passes
        }  # fmt: skip
    )


def pre_unreleased(
    owed: dict[str, tuple[str, bool, tuple[str, ...]]],
    releases: list[tuple[str, str, str | None, str | None]],
    merged: str,
    follows: Callable[[str, str], bool],
) -> bool:
    """Whether a run owing `ops-pre` has no latest release for its current digest at the
    *merged* head, or at a head *merged* follows (`fr.triage.ops_pre_pass._pre_unreleased`,
    review p5-r6): an unpassed typed pre-merge op holds a release whatever the labels say."""
    for run, (digest, pre, _) in owed.items():
        if not pre:
            continue
        mine = [r for r in releases if r[2] == run]
        if not mine or mine[-1][3] != digest:
            return True
        if mine[-1][0] != merged and not follows(mine[-1][0], merged):
            return True
    return False


def _pre_bound(
    owed: dict[str, tuple[str, bool, tuple[str, ...]]],
    releases: list[tuple[str, str, str | None, str | None]],
    head: str,
    patch: str,
) -> bool:
    """Whether every run owing `ops-pre` has its latest release bound to its current digest
    and to the verified *head* or *patch* (`fr.verification.lifecycle.unbound_pre`)."""
    for run, (digest, pre, _) in owed.items():
        if not pre:
            continue
        mine = [r for r in releases if r[2] == run]
        if not mine or mine[-1][3] != digest or (mine[-1][0] != head and mine[-1][1] != patch):
            return False
    return True


def _landing_base(repo: Path, verified: str) -> str:
    """`fr.triage.gitseam.Checkout.landing_base`: on `origin/main`'s first-parent line, the
    commit before the first that holds *verified*. Raises `GateStateUnknownError` when
    `origin/main` cannot be read, does not hold *verified*, or has nothing before it."""
    r = _git(repo, "rev-list", "--first-parent", f"refs/remotes/origin/{BRANCH}", check=False)
    if r.returncode != 0:
        raise GateStateUnknownError(
            f"origin/{BRANCH} could not be read, so the main the PR landed on is unknown: "
            f"{r.stderr.strip()}"
        )
    line = r.stdout.split()
    lo, hi = 0, len(line)  # line[:k] holds verified, line[k:] does not
    while lo < hi:
        mid = (lo + hi) // 2
        got = _git(repo, "merge-base", "--is-ancestor", verified, line[mid], check=False)
        if got.returncode not in (0, 1):
            raise GateStateUnknownError(f"git could not read {verified}: {got.stderr.strip()}")
        lo, hi = (mid + 1, hi) if got.returncode == 0 else (lo, mid)
    if lo == 0 or lo >= len(line):
        raise GateStateUnknownError(
            f"the landing of {verified} on origin/{BRANCH}, and the main before it, cannot be told"
        )
    return line[lo]


def ops_pre_pass_verified(
    cmds: Commands, slug: str, pr: dict[str, object], repo: Path | None = None
) -> bool:
    """R29c (review p3-r4): whether merged *pr*'s `ops-pre` pass label was last added by a
    write-access, non-bot account, and the last comment by such an author that opens with the
    pass marker names the merged head, or a head the merged head follows by a clean
    succession in *repo* (lens l-security-r2). A read that fails raises
    `GateStateUnknownError` with its text (lens l-errors-r1): unknown, never "held"."""
    names = [
        str(x.get("name") if isinstance(x, dict) else x)
        for x in pr.get("labels") or []  # type: ignore[union-attr]
    ]
    label = next((n for n in OPS_PRE_PASS_LABELS if n in names), None)
    if label is None:
        return False
    number = pr.get("number")
    merged = str(pr.get("headRefOid") or "")
    if not merged:
        raise GateStateUnknownError(f"PR #{number}'s merged head was not read")
    seen: dict[str, bool] = {}
    try:
        events = _gh_json(cmds, ["api", "--paginate", "--slurp",
                                 f"repos/{slug}/issues/{number}/events"])  # fmt: skip
        flat = [e for page in events or [] for e in (page or [])]  # type: ignore[union-attr]
        adds = [e for e in flat if isinstance(e, dict) and e.get("event") == "labeled"
                and (e.get("label") or {}).get("name") == label]  # fmt: skip
        if not adds or not _writes(
            cmds, slug, str((adds[-1].get("actor") or {}).get("login") or ""), seen
        ):
            return False
        pages = _gh_json(cmds, ["api", "--paginate", "--slurp",
                                f"repos/{slug}/issues/{number}/comments"])  # fmt: skip
        comments = [c for page in pages or [] for c in (page or [])]  # type: ignore[union-attr]
        found = [
            (m.group("head"), m.group("patch"))
            for c in comments
            if isinstance(c, dict)
            and (m := _OPS_PRE_MARKER_RE.match(str(c.get("body") or "").lstrip()))
            and _writes(cmds, slug, str((c.get("user") or {}).get("login") or ""), seen)
        ]
        owed, _, releases = lifecycle_read(cmds, slug, comments, seen)
    except (ValueError, TypeError, AttributeError) as exc:  # JSONDecodeError is a ValueError
        raise GateStateUnknownError(
            f"PR #{number}'s ops-pre pass could not be verified: {exc}"
        ) from None
    if not found:
        return False
    verified, patch = found[-1]
    if not _pre_bound(owed, releases, verified, patch):
        return False  # §D: a schema-2 run's release names its run and reviewed obligations
    if verified == merged or repo is None:
        return verified == merged
    try:
        return _clean_succession(repo, verified, merged)
    except ReleaseError as exc:  # a git read that failed: unknown
        raise GateStateUnknownError(f"PR #{number}'s ops-pre pass: {exc}") from None


def _post_merge_passes(pr: dict[str, object]) -> list[str]:
    """`fr.labels.post_merge_passes`: *pr*'s `gate:<g>-passed` labels but `ops-pre`'s."""
    names = [
        str(x.get("name") if isinstance(x, dict) else x)
        for x in pr.get("labels") or []  # type: ignore[union-attr]
    ]
    return [n for n in names if n.startswith("gate:") and n.endswith("-passed")
            and n not in OPS_PRE_PASS_LABELS]  # fmt: skip


# `fr.verification.labels.parse_gate_pass`' grammar, read here independently: the first line
# of a gate-pass comment. `tests/unit/test_release_forge.py` holds both readers equal.
_GATE_PASS_RE = re.compile(
    r"<!-- fr:gate-pass (?P<gate>\S+)(?: walks=(?P<walks>\S+))?"
    r"(?: tracker=(?P<tracker>[\w.-]+/[\w.-]+#\d+))?"
    rf"(?: run=(?P<run>{_RUN}) landing=[0-9a-f]{{7,64}} obligations={_DIGEST})? -->"
)
_OLD_GATE_NAMES = {"devops": "ops-post"}
"""`fr.gates.OLD_GATE_NAMES`: an old gate name and the gate it reads as."""


def _new_instance(text: str) -> str:
    """`fr.gates.read_old_gate`: *text* under its gate's new name."""
    gate, sep, env = text.partition("@")
    return f"{_OLD_GATE_NAMES.get(gate, gate)}{sep}{env}"


def _gate_pass(comment: object) -> str | None:
    """The instance a gate-pass comment's first line passes, or None when it is no marker."""
    m = _GATE_PASS_RE.fullmatch(_first_line(comment))
    if m is None:
        return None
    gate, walks = _new_instance(m["gate"]), m["walks"] or "ran"
    if not _INSTANCE_RE.fullmatch(gate) or walks not in ("ran", "owed"):
        return None
    if (walks == "owed") != (m["tracker"] is not None) or (m["run"] and walks != "ran"):
        return None
    return gate


def _comments(cmds: Commands, slug: str, number: object) -> list[object]:
    """PR *number*'s comments, every page; raises `ValueError` (and JSON's) when unread."""
    pages = _gh_json(
        cmds, ["api", "--paginate", "--slurp", f"repos/{slug}/issues/{number}/comments"]
    )
    return [c for page in pages or [] for c in (page or [])]  # type: ignore[union-attr]


def gate_passes_vouched(
    cmds: Commands,
    slug: str,
    pr: dict[str, object],
    seen: dict[str, bool] | None = None,
    *,
    comments_off: bool = False,
    comments: list[object] | None = None,
) -> list[str]:
    """`fr.triage.ops_pre_pass.vouched_passes` (spec 2026-12-batch-only-operator-approves
    R7): merged *pr*'s post-merge pass labels whose newest event added them and was by a
    write-access, non-bot account, and for whose gate instance such an account wrote a
    comment that opens with the `fr:gate-pass` marker; the label alone under *comments_off*
    (`forge_comments_off`). *comments* are the PR's, when the caller read them already. The
    newest label event by `created_at` decides who added a label. A read that fails raises
    `GateStateUnknownError` with its text: unknown, never "passed"."""
    passes = _post_merge_passes(pr)
    if not passes:
        return []
    number = pr.get("number")
    seen = {} if seen is None else seen
    try:
        events = _gh_json(cmds, ["api", "--paginate", "--slurp",
                                 f"repos/{slug}/issues/{number}/events"])  # fmt: skip
        flat = [e for page in events or [] for e in (page or [])]  # type: ignore[union-attr]
        out: list[str] = []
        for label in passes:
            mine = sorted((e for e in flat if isinstance(e, dict)
                           and e.get("event") in ("labeled", "unlabeled")
                           and (e.get("label") or {}).get("name") == label),
                          key=lambda e: str(e.get("created_at") or ""))  # fmt: skip
            if not mine or mine[-1].get("event") != "labeled":
                continue
            login = str((mine[-1].get("actor") or {}).get("login") or "")
            if _writes(cmds, slug, login, seen):
                out.append(label)
        if not out or comments_off:
            return out
        if comments is None:
            comments = _comments(cmds, slug, number)
        passed = {
            gate for c in comments
            if (gate := _gate_pass(c)) is not None and _writes(cmds, slug, _login(c), seen)
        }  # fmt: skip
    except (ValueError, TypeError, AttributeError) as exc:  # JSONDecodeError is a ValueError
        raise GateStateUnknownError(
            f"PR #{number}'s gate passes could not be verified: {exc}"
        ) from None
    return [n for n in out if _new_instance(n[len("gate:") : -len("-passed")]) in passed]


SETTINGS_PATH = ".fr/settings.yaml"


def forge_comments_off(repo: Path) -> bool:
    """Whether the repo's reviewed `forge.comments` is off: `.fr/settings.yaml` on
    `origin/fr-config` when that file's `placement` is quiet, else in the checkout at *repo*,
    as `release_check.read_mode` reads its key from that branch. A missing `origin/fr-config`,
    a file that cannot be read and a value that is neither on nor off raise
    `GateStateUnknownError`: whether a pass label alone counts is then unknown."""
    import yaml

    ref = "refs/remotes/origin/fr-config"
    exists = _git(repo, "show-ref", "--exists", ref, check=False)
    if exists.returncode != 0:
        raise GateStateUnknownError(
            f"origin/fr-config cannot be read, so whether forge.comments is on is unknown: "
            f"{exists.stderr.strip() or 'no such branch'}"
        )

    def settings(where: str, text: str) -> dict[object, object]:
        try:
            doc = yaml.safe_load(text) or {}
        except yaml.YAMLError:
            raise GateStateUnknownError(f"{where} is not valid YAML") from None
        if not isinstance(doc, dict):
            raise GateStateUnknownError(f"{where} is not a mapping")
        return doc

    where = f"origin/fr-config:{SETTINGS_PATH}"
    shown = _git(repo, "show", f"{ref}:{SETTINGS_PATH}", check=False)
    if (
        shown.returncode != 0
        and _git(repo, "ls-tree", "--name-only", ref, SETTINGS_PATH, check=False).stdout.strip()
    ):
        raise GateStateUnknownError(f"{where} cannot be read: {shown.stderr.strip()}")
    doc = settings(where, shown.stdout) if shown.returncode == 0 else {}
    if doc.get("placement") != "quiet":  # no quiet switch: the checkout's settings are reviewed
        where, local = SETTINGS_PATH, repo / SETTINGS_PATH
        try:
            doc = settings(where, local.read_text() if local.exists() else "")
        except OSError as exc:
            raise GateStateUnknownError(f"{where} cannot be read: {exc}") from None
    forge = doc.get("forge") or {}
    value = forge.get("comments", "on") if isinstance(forge, dict) else None
    if value in (True, "on"):
        return False
    if value in (False, "off"):
        return True
    raise GateStateUnknownError(f"{where}: forge.comments is {value!r}, neither on nor off")


def _clean_succession(repo: Path, verified: str, merged: str) -> bool:
    """Whether *merged* follows *verified* only by commits that cannot change the PR's diff
    (`fr.triage.gitseam.Checkout.clean_succession`'s rule): on the first-parent chain, empty
    commits and merges whose tree is the clean automatic merge of their parents and whose
    second parent is on main as it stood before the PR landed (`_landing_base`; lens
    l-security-r2: a merge brings main in, nothing else, and every commit of a merged PR is on
    today's main through its landing). Raises `GateStateUnknownError` when git cannot say,
    or the landing cannot be told."""
    anc = _git(repo, "merge-base", "--is-ancestor", verified, merged, check=False)
    if anc.returncode == 1:
        return False
    if anc.returncode != 0:
        raise GateStateUnknownError(
            f"git could not tell whether {merged} follows {verified}: {anc.stderr.strip()}"
        )
    chain = _out(repo, "rev-list", "--first-parent", "--parents", "--topo-order",
                 f"{verified}..{merged}").splitlines()  # fmt: skip
    if not chain or chain[-1].split()[1:2] != [verified]:
        return False
    before: str | None = None  # main as it stood before the PR landed, read at the first merge
    for line in chain:
        commit, *parents = line.split()
        tree = _out(repo, "rev-parse", f"{commit}^{{tree}}").strip()
        if len(parents) == 1:
            if tree != _out(repo, "rev-parse", f"{parents[0]}^{{tree}}").strip():
                return False
        elif len(parents) == 2:
            r = _git(repo, "merge-tree", "--write-tree", "--no-messages", *parents, check=False)
            if r.returncode != 0 or r.stdout.split()[:1] != [tree]:
                return False
            if before is None:
                before = _landing_base(repo, verified)
            on_main = _git(repo, "merge-base", "--is-ancestor", parents[1], before, check=False)
            if on_main.returncode == 1:
                return False
            if on_main.returncode != 0:
                raise GateStateUnknownError(
                    f"git could not tell whether {parents[1]} is on origin/{BRANCH}: "
                    f"{on_main.stderr.strip()}"
                )
        else:
            return False
    return True


def _repo_slug(cmds: Commands) -> str:
    slug = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if not slug:
        named = cmds.gh_read(["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"])
        slug = named.stdout.strip() if named.returncode == 0 else ""
    return slug if re.fullmatch(r"[\w.-]+/[\w.-]+", slug) else ""


def merged_facts(
    repo: Path, cmds: Commands
) -> tuple[Version | None, str | None, list[dict[str, object]]]:
    """`(last final tag, its date, every PR merged since)`: the forge's merged PRs without the
    ones whose merge is not among the commits after the tag, cross-checked against those
    commits (`landed_prs`); raises `GateStateUnknownError` (the read is the gate's and quiet
    fragments' one)."""
    tag = last_final(repo)
    since = _out(repo, "log", "-1", "--format=%cI", f"refs/tags/{tag.tag}").strip() if tag else None
    args = ["pr", "list", "--state", "merged", "--base", BRANCH, "--limit", str(MERGED_PR_LIMIT)]
    if since:
        args += ["--search", f"merged:>={since}"]
    args += ["--json", MERGED_PR_FIELDS]
    r = cmds.gh_read(args)
    if r.returncode != 0:
        raise GateStateUnknownError(f"the merged-PR read failed: {(r.stderr or r.stdout).strip()}")
    try:
        prs = json.loads(r.stdout or "[]")
    except json.JSONDecodeError as exc:
        raise GateStateUnknownError(f"`gh pr list` did not return JSON: {exc}") from None
    if not isinstance(prs, list) or not all(isinstance(p, dict) for p in prs):
        raise GateStateUnknownError("`gh pr list` did not return a list of PRs")
    if len(prs) >= MERGED_PR_LIMIT:
        raise GateStateUnknownError(
            f"the merged-PR read returned {len(prs)} PRs, its limit: it may be truncated"
        )
    slug = _repo_slug(cmds) if tag is not None or prs else ""
    if (tag is not None or prs) and not slug:  # lens l-errors-r1: unknown, never "held"
        raise GateStateUnknownError(
            "the repo's OWNER/NAME could not be read, so neither the PRs of its commits nor "
            "their gate passes and obligations could be"
        )
    if tag is not None:
        landed = landed_prs(repo, cmds, slug, tag)
        # The forge dates a train's merges when its push lands, after the release commit built
        # on them, so `merged:>=` lists the PRs the last final shipped again (gh#2217); one
        # merged after this checkout is not in it either. An unnamed merge commit is counted.
        since_tag = set(_out(repo, "rev-list", f"refs/tags/{tag.tag}..HEAD").split())
        prs = [p for p in prs if p.get("number") in landed
               or (oid := _merge_commit(p)) is None or oid in since_tag]  # fmt: skip
        read = {int(p["number"]) for p in prs if isinstance(p.get("number"), int)}
        missing = sorted(set(landed) - read)
        why: dict[int, str] = {}
        for n in list(missing):  # R7, gh#1704: a landing the forge closed unmerged still landed
            closed = _closed_unmerged(cmds, n, landed[n][0])
            if isinstance(closed, str):
                why[n] = closed
            else:
                prs.append(closed)
                missing.remove(n)
        if missing:
            names = ", ".join(f"#{n} ({why[n]})" for n in missing)
            raise GateStateUnknownError(
                f"the merged-PR read misses {names}, merged since {tag.tag}"
            )
        for p in prs:  # where it landed: a release reads its fragment no later than the
            if (n := p.get("number")) in landed:  # first release commit after it
                p["landing"] = landed[n][1]  # type: ignore[index]
    # R29c (review p3-r4): an `ops-pre` pass counts only once verified; unverified is held
    passing = [p for p in prs if any(
        (x.get("name") if isinstance(x, dict) else x) in OPS_PRE_PASS_LABELS
        for x in p.get("labels") or [])]  # type: ignore[union-attr]  # fmt: skip
    for p in passing:
        if ops_pre_pass_verified(cmds, slug, p, repo):
            p["opsPrePass"] = "verified"
    # t8-a2: a post-merge pass counts only once vouched for (`passesVouched`, which
    # `fr release status --from-json` reads); none recorded is no pass
    seen: dict[str, bool] = {}
    off = forge_comments_off(repo) if any(_post_merge_passes(p) for p in prs) else False
    # §D: a schema-2 run's typed obligations hold whatever its labels say; every merged PR's
    # comments are read once (a removed label must not hide one), for its obligations and its
    # pass labels alike. A failed read is unknown: the obligations say so, a pass label raises
    for p in prs:
        try:
            comments = _comments(cmds, slug, p["number"])
        except (ValueError, TypeError, AttributeError) as exc:
            if _post_merge_passes(p):
                raise GateStateUnknownError(
                    f"PR #{p['number']}'s gate passes could not be verified: {exc}"
                ) from None
            p["lifecycleUnread"] = _safe_reason(exc)
            continue
        if _post_merge_passes(p):
            p["passesVouched"] = gate_passes_vouched(
                cmds, slug, p, seen, comments_off=off, comments=comments
            )
        try:
            owed, passes, releases = lifecycle_read(cmds, slug, comments, seen)
            merged = str(p.get("headRefOid") or "")
            waits = lifecycle_waits_of(owed, passes, merged)
            if pre_unreleased(owed, releases, merged, partial(_clean_succession, repo)):
                waits = sorted({*waits, "ops-pre"})
        except (ValueError, TypeError, AttributeError, ReleaseError, GateStateUnknownError) as exc:
            p["lifecycleUnread"] = _safe_reason(exc)
            continue
        if waits:
            p["lifecycleWaits"] = waits
    return tag, since, prs


def waiting_prs(
    repo: Path,
    cmds: Commands,
    facts_read: tuple[Version | None, str | None, list[dict[str, object]]] | None = None,
) -> list[dict[str, object]]:
    """What still waits on a post-merge gate (exit-gates R20, R21); raises `GateStateUnknownError`.

    release.py does the credentialed forge read itself (`cmds.gh_read`: every PR merged
    into main since the last final tag, with its labels), checks it covers the PR of every
    commit since that tag (the search index lags), writes the facts to a temp
    file and lets fr decide from them credential-free (`cmds.decide`). A failed read, a
    read at its limit, a PR the read misses or a failed decision is `GateStateUnknownError`.
    A PR the log names that the forge reports closed unmerged counts as landed (spec
    2026-11-26-landing-method R7, gh#1704): a push landing GitHub did not mark merged."""
    tag, since, prs = facts_read if facts_read is not None else merged_facts(repo, cmds)
    facts = {"last_final": tag.tag if tag else None, "since": since, "prs": prs}
    with tempfile.TemporaryDirectory(prefix="fr-release-facts-") as tmp:
        path = Path(tmp) / "facts.json"
        path.write_text(json.dumps(facts))
        try:
            return cmds.decide(repo, path)
        except ReleaseError as exc:
            raise GateStateUnknownError(str(exc)) from None


def merged_from_head(cmds: Commands, head: str) -> list[dict[str, object]]:
    """Every PR merged into main from a head branch named *head*, at any time (p5-r2: the
    previous merge from a reused head); a read that fails or may be truncated refuses."""
    args = ["pr", "list", "--state", "merged", "--base", BRANCH, "--head", head,
            "--limit", str(MERGED_PR_LIMIT), "--json", MERGED_PR_FIELDS]  # fmt: skip
    r = cmds.gh_read(args)
    try:
        prs = json.loads(r.stdout or "[]") if r.returncode == 0 else None
    except json.JSONDecodeError:
        prs = None
    if not isinstance(prs, list) or not all(isinstance(p, dict) for p in prs):
        raise ReleaseError(
            f"the PRs merged from {head!r} cannot be read, so its fragment's freshness cannot "
            f"be told: {(r.stderr or r.stdout).strip()[:200]}"
        )
    if len(prs) >= MERGED_PR_LIMIT:
        raise ReleaseError(f"the PRs merged from {head!r} reached the read's limit")
    return [p for p in prs if p.get("headRefName") == head]


FR_PAGE_CAP = 500
"""A copy of `fr.ghclient.RELEASE_PAGE_CAP`: the pages of `fr`'s activity log a release may
follow (spec 2026-12-batch-release-fragment-pin R2a). tests/unit/test_release_forge.py pins it."""
_PER_PAGE = 100  # as fr's clients read the log, so the cap reaches as far back
_LINK_NEXT = re.compile(r'<([^>]*)>\s*;\s*rel="next"')
_AFTER = re.compile(r"[?&]after=([^&]+)")


def _page_of(out: str) -> tuple[object, str | None]:
    """The entries and the next cursor of one `gh api -i` answer (`fr.ghclient`'s
    `split_response` and `next_cursor`, restated because this script imports no fr)."""
    head, body = "", out
    if out.startswith("HTTP/"):
        for sep in ("\r\n\r\n", "\n\n"):
            if sep in out:
                head, body = out.split(sep, 1)
                break
    cursor = None
    for line in head.splitlines():
        found = _LINK_NEXT.search(line) if line.lower().startswith("link:") else None
        after = _AFTER.search(found.group(1)) if found else None
        if after:
            cursor = unquote(after.group(1))
    return json.loads(body), cursor  # no body is no JSON: a failed read, never the end


def _reaches(entries: object, oldest: datetime | None) -> bool:
    """Whether a page holds a move older than *oldest*, the branch's creation, or a time the
    push log stops at; the log is read no further back."""
    import changes

    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or entry.get("activity_type") == "branch_creation":
            return True
        when = changes.iso_time(entry.get("timestamp"))
        if when is None or oldest is None or when < oldest:
            return True
    return False


def fr_pages(cmds: Commands, slug: str, oldest: datetime | None) -> list[dict[str, object]]:
    """The pages of `fr`'s activity log, newest first, each with the cursor of the next, read
    with `gh_read` back past *oldest* (one page when None), its creation or `FR_PAGE_CAP`
    pages. A read that fails or is no JSON is a `ReleaseError`."""
    pages: list[dict[str, object]] = []
    cursor: str | None = None
    route = f"repos/{slug}/activity?ref=refs/heads/fr&per_page={_PER_PAGE}"
    while len(pages) < FR_PAGE_CAP:
        r = cmds.gh_read(
            ["api", "-i", route + (f"&after={quote(cursor, safe='')}" if cursor else "")]
        )
        if r.returncode != 0:
            raise ReleaseError(f"fr's push log cannot be read: {(r.stderr or r.stdout).strip()}")
        try:
            entries, cursor = _page_of(r.stdout)
        except json.JSONDecodeError as exc:
            raise ReleaseError(f"a page of fr's push log is no JSON: {exc}") from None
        pages.append({"entries": entries, "next": cursor})
        if cursor is None or _reaches(entries, oldest):
            break
    return pages


def placed_prs(
    repo: Path, cmds: Commands, prs: list[dict[str, object]], fr_commit: str
) -> list[dict[str, object]]:
    """*prs* each with where `fr` stood for it (`frCommit`, `frPrevious`), as the wave driver
    places them: the PRs merged from each head before (`merged_from_head`) and the pages of
    `fr`'s push log back past the oldest merge either asks about go to `fr release fragments`,
    which decides with no forge credential (spec 2026-12-batch-release-fragment-pin R5)."""
    import changes

    if not prs:
        return []
    heads = sorted({str(p["headRefName"]) for p in prs if p.get("headRefName")})
    earlier = {head: merged_from_head(cmds, head) for head in heads}
    times = []
    for pr in prs:
        times.append(changes.iso_time(pr.get("mergedAt")))
        key, head = changes.head_key(pr), pr.get("headRefName")
        if key is not None and isinstance(head, str):
            every = [*prs, *earlier.get(head, [])]
            times.append(changes.previous_merge(every, key, pr.get("mergedAt")))
    known = [t for t in times if t is not None]
    slug = _repo_slug(cmds)
    if not slug:
        raise ReleaseError("the repo's OWNER/NAME could not be read, so neither can fr's push log")
    pages = fr_pages(cmds, slug, min(known) if known else None)
    doc = {"schema": FRAGMENTS_SCHEMA, "fr_commit": fr_commit, "pages": pages, "prs": prs,
           "earlier": earlier}  # fmt: skip
    with tempfile.TemporaryDirectory(prefix="fr-release-fragments-") as tmp:
        path = Path(tmp) / "fragments.json"
        path.write_text(json.dumps(doc))
        return cmds.place(repo, path)


FR_TRAILERS_RE = re.compile(
    r"^(?:fr-commit|landed|last-final|waited|asked): .*$\n?|^fr-queue-v1: \{.*\}\n*\Z", re.MULTILINE
)


def release_notes(repo: Path, tag: str) -> str:
    """Read the notes from the tagged commit, never from another train with the same version."""
    body = _out(repo, "log", "-1", "--format=%b", f"refs/tags/{tag}")
    return FR_TRAILERS_RE.sub("", body).strip()


def tag_and_release(repo: Path, version: str, cmds: Commands) -> None:
    """The annotated tag and the GitHub Release, exactly as auto-tag.yml made them; an RC
    is published as a GitHub pre-release (R20)."""
    tag = Version.parse(version).tag
    _git(repo, *_bot("tag", "-a", tag, "-m", tag))
    pushed = _git(repo, "push", "--quiet", REMOTE, f"refs/tags/{tag}", auth=True, check=False)
    if pushed.returncode != 0 and not _remote_tag_is_head(repo, tag):
        _git(repo, "tag", "--delete", tag)
        raise ReleaseError(f"git push {tag} failed: {pushed.stderr.strip()}")
    # A dispatch run and a push run can both reach here (gh#1291 gave them separate
    # concurrency groups): the one that loses the race finds the other's identical
    # tag, or its Release, and is done, not red.
    if pushed.returncode != 0 and release_exists(tag, cmds):
        print(f"{tag} was tagged and released by a concurrent run")
        return
    create_release(repo, version, cmds)
    print(f"tagged and released {tag}")


def _remote_tag_is_head(repo: Path, tag: str) -> bool:
    """Whether origin already has *tag* on the commit HEAD is (a concurrent run's)."""
    # Both patterns: an exact ref alone does not list the peeled `^{}` line.
    ref = f"refs/tags/{tag}"
    r = _git(repo, "ls-remote", "--tags", REMOTE, ref, f"{ref}^{{}}", check=False)
    if r.returncode != 0:
        return False
    refs = dict(reversed(line.split("\t", 1)) for line in r.stdout.splitlines() if "\t" in line)
    # An annotated tag lists its peeled commit as `<ref>^{}`; a light one only itself.
    remote = refs.get(f"refs/tags/{tag}^{{}}") or refs.get(f"refs/tags/{tag}")
    return remote == _rev(repo, "HEAD")


def create_release(repo: Path, version: str, cmds: Commands) -> None:
    """The GitHub Release for *version*'s tag, which must already exist."""
    parsed = Version.parse(version)
    tag = parsed.tag
    args = ["release", "create", tag, "--title", tag, "--verify-tag"]
    notes = release_notes(repo, tag)
    if notes:
        args += ["--notes", notes]
    if parsed.is_rc:
        args.append("--prerelease")
    args.append("--generate-notes")
    r = cmds.gh(args)
    if r.returncode != 0 and not release_exists(tag, cmds):  # a concurrent run's is fine
        raise ReleaseError(f"gh release create {tag} failed: {r.stderr.strip()}")


def release_exists(tag: str, cmds: Commands) -> bool:
    """Whether *tag* has a GitHub Release. Only "not found" is a no: any other failed
    read refuses, because guessing either way is wrong (a duplicate create, or a tag
    left without its Release for good)."""
    r = cmds.gh(["release", "view", tag, "--json", "tagName"])
    if r.returncode == 0:
        return True
    err = (r.stderr or r.stdout).strip()
    if "not found" in err.lower():
        return False
    raise ReleaseError(f"cannot tell whether {tag} has a GitHub Release: {err}")
