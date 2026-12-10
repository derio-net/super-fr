"""Which lane a CI run takes, and whether `ci-ok` passes it (spec 2026-11-24-ci-economy).

`ci.yml`'s first job, `classify`, picks one lane per run:

- `landed` (R5): a push to `main` whose sha already has a successful run of this CI
  workflow, triggered by a push to an `fr-queue/` branch. Only `validate-artifacts`
  runs again.
- `light` (R15, R16): a pull request whose diff changes nothing installable
  (`installable.is_installable`), nothing under `tests/` and nothing under `.github/`.
  The scoped tests run instead of the shards.
- `deferred` (spec 2026-11-29-run-state-ci-cost R3): a pull request from this repository
  that is a draft and does not carry the request label `.fr/ci.yaml` declares. The PR is
  read live from the forge, so a re-run sees the label; a failed read never defers.
  Only the `defer` job runs, and it cancels the run.
- `bookkeeping` (spec 2026-11-29-run-state-ci-cost R11-R13): a pull request run that is
  not deferred, whose merge commit's code tree (`code_tree`, fr's definition) equals the
  tree an earlier `full` or `light` run of this PR recorded on its successful `ci-ok`
  (`record`), and whose PR head's code tree equals that run's PR head's (the sha GitHub
  reports for it), so the notice was written by this same ci.yml and ci_lane.py. Only
  the jobs an artifact change can break run.
- `reused` (spec 2026-11-29-run-state-ci-cost R23): a pull request run, tried before
  `bookkeeping`, whose PR head sha and merge commit's full git tree (records included)
  equal those of an earlier run that `bookkeeping` would trust, the newest completed run
  on those inputs being that green one (a newer red run is never masked). Only `classify`
  and `ci-ok` run. A re-run (`GITHUB_RUN_ATTEMPT` above 1) never reuses, and a cancelled
  or skipped candidate is passed over only on its first attempt. On any failed read
  (git, the forge, a record) neither `reused` nor `bookkeeping` is chosen.
- `full`: everything else, and every answer this script cannot reach for sure.

`ci-ok` records its lane first (`record`, R12): a `ci-lane` notice annotation holding
three tokens, `<lane> <code tree> <merge tree>`, the merge tree being git's own tree id of
the tested commit (`git rev-parse <sha>^{tree}`). A two-token notice written before the
2026-11-30 amendment is still trusted for `bookkeeping`, never for `reused`.

`ci-ok` then asks `verdict` whether the needed jobs' results satisfy the lane (R17).

Subcommands:

    ci_lane.py classify --base <ref> [--pr <n> --repo <o/r> [--head-ref <ref>]
                        [--merge-sha <sha>] [--head-sha <sha>]]   (pull_request)
    ci_lane.py landed --sha <sha> --run <id> --repo <o/r>   (push to main)
    ci_lane.py record --lane <lane> --rev <sha>             (ci-ok, before the verdict)
    ci_lane.py verdict                                      (ci-ok; reads LANE, NEEDS)

`classify` and `landed` append `lane=<lane>` (and `trusted_run=<id>`) to
`$GITHUB_OUTPUT`. Stdlib only, so it runs under `uv run --no-project`, like the other
scripts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from installable import is_installable  # noqa: E402

FULL = "full"
LIGHT = "light"
LANDED = "landed"
DEFERRED = "deferred"
BOOKKEEPING = "bookkeeping"
REUSED = "reused"
LANES = (FULL, LIGHT, LANDED, DEFERRED, BOOKKEEPING, REUSED)

# Paths outside the installable set that still change what the suite tests or how
# CI runs it (R15): a light lane over them would skip the very tests they change.
FULL_PREFIXES = ("tests/", ".github/")

Runner = Callable[..., subprocess.CompletedProcess[Any]]


def lane_for(paths: Sequence[str]) -> str:
    """`light` when every path is non-installable and outside `tests/` and `.github/`;
    `full` otherwise, and for an empty list (a diff that names nothing proves nothing)."""
    if not paths:
        return FULL
    for path in paths:
        if is_installable(path) or path.startswith(FULL_PREFIXES):
            return FULL
    return LIGHT


def _git(args: Sequence[str], cwd: Path | None, env: Mapping[str, str] | None) -> bytes:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, env=_git_env(env)
    ).stdout


def _git_env(env: Mapping[str, str] | None) -> dict[str, str] | None:
    # The output file is ours; git sees the process environment otherwise.
    return None if env is None else {**os.environ, **env}


def pull_request_lane(
    base: str, *, cwd: Path | None = None, env: Mapping[str, str] | None = None
) -> str:
    """The lane of the pull request checked out at *cwd*.

    A `pull_request` checkout's HEAD is a merge commit whose second parent is the PR
    head; with one parent, HEAD is the head. The diff runs from the merge base with
    `origin/<base>` to that head, so a later change on the base is not the PR's. Any
    git failure reads `full`.
    """
    try:
        try:
            _git(["rev-parse", "--verify", "--quiet", "HEAD^2"], cwd, env)
            head = "HEAD^2"
        except subprocess.CalledProcessError:
            head = "HEAD"
        merge_base = _git(["merge-base", f"origin/{base}", head], cwd, env).decode().strip()
        diff = _git(["diff", "--no-renames", "--name-only", "-z", merge_base, head, "--"], cwd, env)
    except subprocess.CalledProcessError as exc:
        return _fallback(f"git {' '.join(map(str, exc.cmd[1:3]))} failed (exit {exc.returncode})")
    except OSError as exc:
        return _fallback(f"git could not run: {exc}")
    return lane_for([os.fsdecode(p) for p in diff.split(b"\0") if p])


def _fallback(cause: str) -> str:
    """The full lane, saying why on stderr: a fallback the job log does not name reads
    as a lane that was chosen (lens review l-errors-r1)."""
    print(f"ci_lane: {cause}; taking the full lane", file=sys.stderr)
    return FULL


# R6. A top-level `request_label: <scalar>` line of `.fr/ci.yaml`, read without PyYAML (the
# runner's python3 has none): double-quoted, single-quoted or plain, then an optional comment.
_REQUEST_LABEL = re.compile(
    r"""^request_label:[ \t]*(?:"([^"\\]*)"|'([^']*)'|([^\s#"'\[\]{}&*!|>%@`,][^#]*?))?"""
    r"[ \t]*(?:#.*)?$"
)


CONFIG_REF = "origin/fr-config"
ARTIFACT_REF = "origin/fr"
_PLACEMENT = re.compile(r"""^placement:[ \t]*["']?([A-Za-z]+)["']?[ \t]*(?:#.*)?$""", re.M)


def _show(checkout: Path, spec: str) -> str | None:
    """`git show <spec>` as text, or None when git cannot show it (no ref, no path)."""
    try:
        done = subprocess.run(
            ["git", "show", spec], cwd=checkout, capture_output=True, check=False
        )
    except OSError:
        return None
    if done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", "replace")


def _ref_exists(checkout: Path, ref: str) -> bool:
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
            cwd=checkout,
            capture_output=True,
            check=False,
        )
    except OSError:
        return False
    return done.returncode == 0


def config_text(checkout: Path, rel: str) -> str | None:
    """`.fr/<rel>` as the repo keeps it (spec 2026-12-09-quiet-cutover R25), or None when
    it holds no such file. This script shares no code with `fr`: the placement is the
    `placement:` line of `origin/fr-config:.fr/settings.yaml`. Under `quiet` the file is
    `git show origin/fr-config:.fr/<rel>` and the checkout's own copy is never read (a pull
    request's branch does not choose which configuration is trusted); under any other
    placement it is the checkout's file. The value read is data: nothing here runs it.
    Exits 2, naming the fetch, when `origin/fr` holds the repo's artifacts but
    `origin/fr-config` was not fetched (the checkout would read as `repo`)."""
    switch = _show(checkout, f"{CONFIG_REF}:.fr/settings.yaml")
    match = _PLACEMENT.search(switch) if switch is not None else None
    if match is not None and match.group(1) == "quiet":
        return _show(checkout, f"{CONFIG_REF}:.fr/{rel}")
    own = checkout / ".fr" / rel
    try:
        return own.read_text("utf-8")
    except UnicodeDecodeError:  # one class per clause: ruff would unparenthesise a tuple
        return None
    except OSError:
        pass
    if switch is None and _ref_exists(checkout, ARTIFACT_REF):
        print(
            f"ci_lane: origin/fr holds fr's artifacts but {CONFIG_REF} was not fetched, so "
            f".fr/{rel} cannot be read: run `git fetch origin fr-config` (checkout with "
            "fetch-depth: 0) and run again",
            file=sys.stderr,
        )
        raise SystemExit(2)
    return None


def request_label(checkout: Path) -> str | None:
    """The request label `.fr/ci.yaml` declares for *checkout* (`config_text`), or None when
    the file, the key or a plain non-empty scalar value is missing (R6)."""
    text = config_text(checkout, "ci.yaml")
    if text is None:
        return None
    for line in text.splitlines():
        if not line.startswith("request_label:"):
            continue
        match = _REQUEST_LABEL.match(line)
        if match is None:
            return None
        value = next((g for g in match.groups() if g is not None), "").strip()
        return value or None
    return None


def deferred_lane(pr_json: object, request_label: str | None, base_repo: str) -> bool:
    """Whether a pull request run defers (R3): *pr_json* (`GET repos/{o}/{r}/pulls/{n}`) is
    a draft whose head repository is *base_repo* and whose labels do not hold the declared
    *request_label*, compared case-insensitively as GitHub compares label names (review
    p3-r4). Any other shape, a fork and an undeclared label never defer."""
    if not isinstance(pr_json, dict) or not isinstance(request_label, str) or not request_label:
        return False
    if pr_json.get("draft") is not True:
        return False
    head = pr_json.get("head")
    repo = head.get("repo") if isinstance(head, dict) else None
    if not isinstance(repo, dict) or repo.get("full_name") != base_repo:
        return False
    labels = pr_json.get("labels")
    if not isinstance(labels, list):
        return False
    names = {
        label["name"].casefold()
        for label in labels
        if isinstance(label, dict) and isinstance(label.get("name"), str)
    }
    return request_label.casefold() not in names


def pr_deferred(checkout: Path, pr: str, repo: str, *, runner: Runner) -> bool:
    """Read the PR live and decide `deferred_lane`; a checkout with no request label reads
    nothing, and a read that fails or does not parse does not defer (a skip needs proof)."""
    label = request_label(checkout)
    if label is None:
        return False
    try:
        proc = runner(
            ["gh", "api", f"repos/{repo}/pulls/{pr}"], capture_output=True, text=True, check=False
        )
    except OSError as exc:
        print(f"ci_lane: gh could not run: {exc}; not deferring", file=sys.stderr)
        return False
    if proc.returncode != 0:
        print(
            f"ci_lane: gh api exit {proc.returncode} reading PR {pr}; not deferring",
            file=sys.stderr,
        )
        return False
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        print(f"ci_lane: PR {pr} read returned no JSON; not deferring", file=sys.stderr)
        return False
    except TypeError:
        print(f"ci_lane: PR {pr} read returned no JSON; not deferring", file=sys.stderr)
        return False
    return deferred_lane(payload, label, repo)


CI_WORKFLOW = ".github/workflows/ci.yml"
QUEUE_BRANCH_PREFIX = "fr-queue/"


# R11. fr's code tree (`fr.run.code_tree`), mirrored rather than imported: this script is
# stdlib only and runs on the runner's own python3. `test_ci_lane_bookkeeping.py` pins both
# constants and the hash to fr's over a fixture repo. fr leaves no prefix out under the
# quiet placement, where its artifacts live on another branch; a repo whose CI runs this
# script keeps them in the product, so the prefixes always apply here.
ARTIFACT_ROOT = "docs/fr"
"""A copy of `fr.artifacts.paths.ARTIFACT_ROOT`: this script runs `--no-project`, so it cannot
import it. tests/unit/test_tripwire_artifact_root.py pins the two equal."""
ARTIFACT_PREFIXES: tuple[str, ...] = (f"{ARTIFACT_ROOT}/", "docs/acceptance/")
ISOLATION_MARKER = ".fr-isolation"


def code_tree(rev: str, cwd: Path | None) -> str | None:
    """sha256 over `git ls-tree -r -z --full-tree <rev>`, fr's artifact trees and the
    isolation marker removed: byte for byte what `fr.run.code_tree.code_tree` hashes.
    Raises `subprocess.CalledProcessError` when git cannot read *rev*.

    None when any path holds a carriage return or is not UTF-8 (review p2-r5). fr reads
    `ls-tree` as text, which turns a `\r` into `\n` and refuses bytes that do not
    decode, so its tree of such a commit is not this hash, or is none. No tree means no
    notice and no bookkeeping lane: the diff lane, which is always safe."""
    raw = _git(["ls-tree", "-r", "-z", "--full-tree", rev], cwd, None)
    if b"\r" in raw:
        return None
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    prefixes = tuple(p.encode() for p in ARTIFACT_PREFIXES)
    marker = ISOLATION_MARKER.encode()
    kept = [
        entry
        for entry in raw.split(b"\0")
        if entry and (path := entry.partition(b"\t")[2]) != marker and not path.startswith(prefixes)
    ]
    return hashlib.sha256(b"\0".join(kept)).hexdigest()


# R12. What `record` writes on ci-ok and a later classify reads back.
NOTICE_TITLE = "ci-lane"
_TREE = re.compile(r"[0-9a-f]{64}")
# R12 (amendment 2026-11-30): git's own tree id of the merge commit, sha-1 or sha-256.
_GIT_TREE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# R11, R23. A trusted run tested the code itself; a bookkeeping, reused or landed run
# trusted another.
TRUSTED_LANES = frozenset({FULL, LIGHT})
MAX_CANDIDATES = 50
CI_OK = "ci-ok"
_SHA = re.compile(r"[0-9a-f]{40}")
NO_TREE = "a path in the tree is not UTF-8 or holds a carriage return"


def parse_notice(text: object) -> tuple[str, str, str | None] | None:
    """`(lane, code tree, merge tree | None)` from a `<lane> <code tree> [<merge tree>]`
    notice, or None for anything else: two or three tokens split by one space, a known
    lane, a lowercase sha256 hex code tree and, when there, git's lowercase hex tree id of
    the merge commit. A two-token notice was written before the 2026-11-30 amendment: it
    is still trusted for `bookkeeping` (R11) and never for `reused` (R23)."""
    if not isinstance(text, str):
        return None
    parts = text.split(" ")
    if len(parts) not in (2, 3):
        return None
    lane, tree = parts[0], parts[1]
    merge_tree = parts[2] if len(parts) == 3 else None
    if lane not in LANES or not _TREE.fullmatch(tree):
        return None
    if merge_tree is not None and not _GIT_TREE.fullmatch(merge_tree):
        return None
    return lane, tree, merge_tree


def bookkeeping_run(
    runs_json: object,
    notices: Mapping[int, tuple[str | None, str | None]],
    pr: int | str,
    tree: str,
    base_repo: str,
    this_run: int | str,
    head_tree: str,
    head_tree_of: Callable[[str], str | None],
) -> int | None:
    """The id of the newest earlier run this one may trust for the bookkeeping lane (R11).

    *runs_json* is a `GET repos/{repo}/actions/runs` payload, newest first; at most its
    first `MAX_CANDIDATES` runs are considered. A candidate is this CI workflow (`path`),
    lists *pr* in `pull_requests`, ran from *base_repo* (`head_repository`), concluded
    `success` and is not *this_run*. *notices* is read with `.get(run id)`, in that order,
    so a lazy mapping reads the forge only as far as needed: `(annotation text | None,
    ci-ok conclusion | None)`. The run is trusted when its ci-ok succeeded, its notice
    names a `full` or `light` lane and *tree*, and `head_tree_of(its head_sha)` equals
    *head_tree*, this run's PR head code tree. Any other shape trusts nothing.

    The notice is written by the candidate's own code, so on its own it proves nothing: a
    commit with a doctored ci_lane.py could print any tree (review p2-r1). `head_sha` is
    GitHub's; equal head code trees mean the candidate ran this ci.yml and this ci_lane.py,
    so its notice can be believed. *head_tree_of* is called only for a candidate whose
    notice already matched, and returns None for a head it cannot read.
    """
    for run_id, run in _candidates(runs_json, pr, base_repo, this_run):
        if run.get("conclusion") != "success":
            continue
        parsed = _trusted_notice(notices, run_id, tree)
        sha = run.get("head_sha")
        if parsed and isinstance(sha, str) and _SHA.fullmatch(sha):
            if head_tree_of(sha) == head_tree:
                return run_id
    return None


def _candidates(
    runs_json: object, pr: int | str, base_repo: str, this_run: int | str
) -> Iterator[tuple[int, dict[str, Any]]]:
    """`(id, run)` of each of the first `MAX_CANDIDATES` runs, newest first, that is this
    CI workflow's run (`path`) of *pr* (`pull_requests`) from *base_repo*
    (`head_repository`) and is not *this_run*. Any other payload shape yields nothing."""
    runs = runs_json.get("workflow_runs") if isinstance(runs_json, dict) else None
    if not isinstance(runs, list):
        return
    for run in runs[:MAX_CANDIDATES]:
        if not isinstance(run, dict):
            continue
        run_id = run.get("id")
        if not isinstance(run_id, int) or isinstance(run_id, bool):
            continue
        prs = run.get("pull_requests")
        numbers = (
            {str(p.get("number")) for p in prs if isinstance(p, dict)}
            if isinstance(prs, list)
            else set()
        )
        head = run.get("head_repository")
        if (
            str(run.get("path") or "").split("@", 1)[0] == CI_WORKFLOW
            and str(pr) in numbers
            and isinstance(head, dict)
            and head.get("full_name") == base_repo
            and str(run_id) != str(this_run)
        ):
            yield run_id, run


def _notice_of(
    notices: Mapping[int, tuple[str | None, str | None]], run_id: int
) -> tuple[tuple[str, str, str | None] | None, str | None]:
    """`(parsed notice | None, ci-ok conclusion | None)` of one run's record."""
    record = notices.get(run_id)
    if not isinstance(record, tuple) or len(record) != 2:
        return None, None
    text, conclusion = record
    return parse_notice(text), conclusion if isinstance(conclusion, str) else None


def _trusted_notice(
    notices: Mapping[int, tuple[str | None, str | None]], run_id: int, tree: str
) -> tuple[str, str, str | None] | None:
    """The run's notice when its ci-ok succeeded and it names a trusted lane and *tree*."""
    parsed, conclusion = _notice_of(notices, run_id)
    if conclusion == "success" and parsed and parsed[0] in TRUSTED_LANES and parsed[1] == tree:
        return parsed
    return None


# R23. A completed run's conclusion that says nothing about its inputs: passed over.
_NO_VERDICT = frozenset({"cancelled", "skipped"})
# R23 (review p1-r1). A green run on identical inputs that itself rested on an older
# trusted run: it proves nothing new, so the walk goes on to the run it trusted.
_RESTED = frozenset({BOOKKEEPING, REUSED})


class RecordUnreadableError(Exception):
    """A candidate run's ci-ok record could not be read (R23, review p1-r2): neither
    `reused` nor `bookkeeping` may be chosen, since the unread run might be a red one."""


def reused_run(
    runs_json: object,
    notices: Mapping[int, tuple[str | None, str | None]],
    pr: int | str,
    tree: str,
    merge_tree: str,
    base_repo: str,
    this_run: int | str,
    head_sha: str,
) -> int | None:
    """The id of the earlier run this one may reuse (R23), or None.

    Candidates are `bookkeeping_run`'s (this CI workflow, *pr*, *base_repo*, not *this_run*,
    the first `MAX_CANDIDATES`, newest first) that ran on *head_sha* and completed. Walking
    them newest first, a cancelled or skipped run is passed over when its `run_attempt` is 1
    and blocks reuse otherwise (a re-run's conclusion hides its earlier attempt, which may
    have been red); any other is read from *notices* (which must hold a red run's notice
    too). The first whose notice records *merge_tree* decides: it is reused when it
    succeeded and is trusted as `bookkeeping_run` trusts (a `full` or `light` lane, *tree*,
    a successful ci-ok), and otherwise nothing is reused, so a newer red run on identical
    inputs is never masked by an older green one. A green `bookkeeping` or `reused` run on
    identical inputs is passed over: it rested on an older trusted run, which the walk then
    reaches. A green run whose notice names another merge tree, or none (a two-token
    notice), is passed over; a red run only when its notice names another merge tree. A run
    whose record cannot be read raises `RecordUnreadableError`, naming the cause when
    *notices* keeps one (`causes`, by run id): the caller then chooses neither `reused` nor
    `bookkeeping`.

    The head sha is GitHub's and equal to this run's, so the head-code-tree check of
    `bookkeeping_run` holds by identity and is not repeated."""
    for run_id, run in _candidates(runs_json, pr, base_repo, this_run):
        if run.get("head_sha") != head_sha or run.get("status") != "completed":
            continue
        conclusion = run.get("conclusion")
        if conclusion in _NO_VERDICT:
            # Lens l-security-r1: a re-run's conclusion hides its earlier attempt, which
            # may have been red, so only a first attempt's says nothing about its inputs.
            if run.get("run_attempt") == 1:
                continue
            return None
        parsed, _ = _notice_of(notices, run_id)
        if parsed is None:
            causes = getattr(notices, "causes", None)
            cause = causes.get(run_id) if isinstance(causes, dict) else None
            raise RecordUnreadableError(f"run {run_id}: {cause or 'no readable ci-lane notice'}")
        if conclusion != "success":
            if parsed[2] is None or parsed[2] == merge_tree:
                return None
            continue
        if parsed[2] == merge_tree:
            if parsed[0] in _RESTED and parsed[1] == tree:
                continue
            return run_id if _trusted_notice(notices, run_id, tree) else None
    return None


def _gh_json(runner: Runner, path: str) -> object | None:
    """One `gh api <path>` read, parsed; None (said on stderr) for any failure."""
    try:
        proc = runner(["gh", "api", path], capture_output=True, text=True, check=False)
    except OSError as exc:
        print(f"ci_lane: gh could not run: {exc}", file=sys.stderr)
        return None
    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()
        print(
            f"ci_lane: gh api {path} exit {proc.returncode}: {err[-1] if err else 'no output'}",
            file=sys.stderr,
        )
        return None
    try:
        return json.loads(proc.stdout)
    except ValueError:
        print(f"ci_lane: gh api {path} returned no JSON", file=sys.stderr)
        return None
    except TypeError:
        print(f"ci_lane: gh api {path} returned no JSON", file=sys.stderr)
        return None


def _ci_ok_record(
    runner: Runner,
    repo: str,
    run_id: int,
    *,
    any_conclusion: bool = False,
    causes: dict[int, str] | None = None,
) -> tuple[str | None, str | None]:
    """`(notice text | None, ci-ok conclusion | None)` of one run's latest attempt. A read
    that fails, a ci-ok that is missing or twice there, and an annotation list holding no
    `ci-lane` notice or more than one, all read None: that candidate is not trusted. Each
    of those, and a notice that does not parse, is said on stderr (lens l-errors-r3) and
    kept in *causes* under *run_id*, so a refusal can name it.

    The notice of a ci-ok that did not succeed is read only with *any_conclusion*: the
    reused lane must know a red run's inputs to tell whether it masks one (R23)."""

    def unread(cause: str, conclusion: str | None = None) -> tuple[None, str | None]:
        print(f"ci_lane: run {run_id}: {cause}", file=sys.stderr)
        if causes is not None:
            causes[run_id] = cause
        return None, conclusion

    jobs = _gh_json(runner, f"repos/{repo}/actions/runs/{run_id}/jobs?filter=latest&per_page=100")
    listed = jobs.get("jobs") if isinstance(jobs, dict) else None
    if not isinstance(listed, list):
        return unread("the jobs read failed")
    ci_oks = [j for j in listed if isinstance(j, dict) and j.get("name") == CI_OK]
    if not ci_oks:
        return unread("no ci-ok job")
    if len(ci_oks) != 1:
        return unread(f"{len(ci_oks)} ci-ok jobs")
    conclusion = ci_oks[0].get("conclusion")
    conclusion = conclusion if isinstance(conclusion, str) else None
    check_run = str(ci_oks[0].get("check_run_url") or "").rsplit("/", 1)[-1]
    if conclusion != "success" and not any_conclusion:
        return None, conclusion
    if not check_run.isdigit():
        return unread("ci-ok names no check run", conclusion)
    annotations = _gh_json(runner, f"repos/{repo}/check-runs/{check_run}/annotations?per_page=100")
    if not isinstance(annotations, list):
        return unread("the annotations read failed", conclusion)
    texts = [
        a.get("message")
        for a in annotations
        if isinstance(a, dict)
        and a.get("annotation_level") == "notice"
        and a.get("title") == NOTICE_TITLE
    ]
    if len(texts) != 1:
        return unread(f"{len(texts)} ci-lane notices", conclusion)
    if not isinstance(texts[0], str) or parse_notice(texts[0]) is None:
        unread(f"a ci-lane notice that does not parse: {texts[0]!r}", conclusion)
        return (texts[0] if isinstance(texts[0], str) else None), conclusion
    return texts[0], conclusion


class _LazyRecords(Mapping[int, "tuple[str | None, str | None]"]):
    """Each run's ci-ok record, read from the forge the first time it is asked for."""

    def __init__(self, runner: Runner, repo: str, *, any_conclusion: bool = False) -> None:
        self._runner, self._repo, self._any = runner, repo, any_conclusion
        self._read: dict[int, tuple[str | None, str | None]] = {}
        self.causes: dict[int, str] = {}
        """Why a run's notice reads None or does not parse, by run id (lens l-errors-r3)."""

    def __getitem__(self, run_id: int) -> tuple[str | None, str | None]:
        if run_id not in self._read:
            self._read[run_id] = _ci_ok_record(
                self._runner, self._repo, run_id, any_conclusion=self._any, causes=self.causes
            )
        return self._read[run_id]

    def __iter__(self) -> Iterator[int]:
        return iter(self._read)

    def __len__(self) -> int:
        return len(self._read)


def _tree_for_lane(rev: str, what: str, cwd: Path | None) -> str | None:
    """`code_tree(rev)`, or None said on stderr: a failure here means no bookkeeping lane."""
    try:
        tree = code_tree(rev, cwd)
    except subprocess.CalledProcessError as exc:
        print(
            f"ci_lane: git ls-tree {rev} ({what}) failed (exit {exc.returncode}); "
            "no bookkeeping lane",
            file=sys.stderr,
        )
        return None
    except OSError as exc:
        print(f"ci_lane: git could not run: {exc}; no bookkeeping lane", file=sys.stderr)
        return None
    if tree is None:
        print(f"ci_lane: {what} {rev}: {NO_TREE}; no bookkeeping lane", file=sys.stderr)
    return tree


class _HeadTrees:
    """A candidate run's PR head code tree by sha, read once each (review p2-r1).

    classify's checkout has the full history of every branch, so a head this PR still
    reaches is already here. A head a force-push left behind is in no ref, so it is fetched
    by sha. The fetch has no `--depth`: in a full clone it brings only the missing objects,
    and it adds no shallow boundary, which a `--depth=1` fetch would, and which could cut
    the history the diff lane's merge base walks. A head that cannot be fetched (a private
    repo with no credential in the checkout, a sha GitHub has collected) reads None, which
    trusts nothing."""

    def __init__(self, cwd: Path | None) -> None:
        self._cwd = cwd
        self._read: dict[str, str | None] = {}

    def __call__(self, sha: str) -> str | None:
        if sha not in self._read:
            self._read[sha] = self._tree(sha)
        return self._read[sha]

    def _tree(self, sha: str) -> str | None:
        quiet = {"GIT_TERMINAL_PROMPT": "0"}
        try:
            try:
                _git(["cat-file", "-e", f"{sha}^{{commit}}"], self._cwd, quiet)
            except subprocess.CalledProcessError:
                _git(["fetch", "--no-tags", "--quiet", "origin", sha], self._cwd, quiet)
            return code_tree(sha, self._cwd)
        except subprocess.CalledProcessError as exc:
            cause = f"git {' '.join(map(str, exc.cmd[1:3]))} failed (exit {exc.returncode})"
        except OSError as exc:
            cause = f"git could not run: {exc}"
        print(f"ci_lane: candidate head {sha} could not be read: {cause}", file=sys.stderr)
        return None


def bookkeeping_lane(
    repo: str,
    pr: str,
    head_ref: str,
    merge_sha: str,
    this_run: str,
    *,
    runner: Runner,
    cwd: Path | None,
    head_sha: str | None = None,
    reuse: bool = False,
    run_attempt: int = 1,
) -> dict[str, str]:
    """`lane=bookkeeping` and the run it trusts, or `{}` when no run qualifies or anything
    cannot be read (R11): the caller then takes the lane the diff gives. With *reuse*,
    `lane=reused` and the run it reuses is tried first, over the same list of runs (R23);
    a *run_attempt* above 1 (a re-run) reuses nothing.

    *head_sha* is this run's PR head (the event's `pull_request.head.sha`); without it, the
    merge commit's second parent. A merge commit with one parent and no *head_sha* gives
    no head to compare, so no lane."""
    tree = _tree_for_lane(merge_sha, "merge commit", cwd)
    if tree is None:
        return {}
    head = head_sha or f"{merge_sha}^2"
    head_tree = _tree_for_lane(head, "PR head", cwd)
    if head_tree is None:
        return {}
    # R11 (review p2-r3, p2-r4): ci.yml's own runs, so the 50 are ci.yml's 50 newest; the
    # branch is percent-encoded, so a `+`, `&` or `#` in it stays one query value.
    branch = urllib.parse.quote(head_ref, safe="")
    runs = _gh_json(
        runner,
        f"repos/{repo}/actions/workflows/ci.yml/runs"
        f"?event=pull_request&branch={branch}&per_page={MAX_CANDIDATES}",
    )
    if runs is None:
        print(
            "ci_lane: the PR's earlier runs could not be read; no bookkeeping lane", file=sys.stderr
        )
        return {}
    if reuse:
        try:
            found = _reused_lane(
                runs, repo, pr, tree, merge_sha, head, this_run, runner, cwd, run_attempt
            )
        except RecordUnreadableError as exc:
            print(f"ci_lane: {exc}; neither reused nor bookkeeping lane (R23)", file=sys.stderr)
            return {}
        if found:
            return found
    trusted = bookkeeping_run(
        runs, _LazyRecords(runner, repo), pr, tree, repo, this_run, head_tree, _HeadTrees(cwd)
    )
    if trusted is None:
        print(
            f"ci_lane: no earlier full or light run of PR {pr} recorded code tree {tree}",
            file=sys.stderr,
        )
        return {}
    return {"lane": BOOKKEEPING, "trusted_run": str(trusted)}


def _git_tree(rev: str, cwd: Path | None) -> str:
    """git's own tree id of *rev* (`git rev-parse <rev>^{tree}`): every path, records too."""
    return _git(["rev-parse", "--verify", "--quiet", f"{rev}^{{tree}}"], cwd, None).decode().strip()


def _reused_lane(
    runs: object,
    repo: str,
    pr: str,
    tree: str,
    merge_sha: str,
    head: str,
    this_run: str,
    runner: Runner,
    cwd: Path | None,
    run_attempt: int = 1,
) -> dict[str, str]:
    """`lane=reused` and the run it reuses, or `{}` (R23). A *run_attempt* above 1 is `{}`:
    "Re-run all jobs" keeps the run's id, so the walk would pass over this red run and reach
    an older green one (lens l-security-r1). A failed git read, like an unreadable candidate
    record, raises `RecordUnreadableError` (the caller then picks neither, lens
    l-docs-accuracy-r1)."""
    if run_attempt != 1:
        print(f"ci_lane: run attempt {run_attempt} is a re-run; no reused lane", file=sys.stderr)
        return {}
    try:
        merge_tree = _git_tree(merge_sha, cwd)
        head_sha = _git(["rev-parse", "--verify", "--quiet", f"{head}^{{commit}}"], cwd, None)
    except subprocess.CalledProcessError as exc:
        raise RecordUnreadableError(
            f"git {' '.join(map(str, exc.cmd[1:]))} failed (exit {exc.returncode})"
        ) from exc
    except OSError as exc:
        raise RecordUnreadableError(f"git could not run: {exc}") from exc
    records = _LazyRecords(runner, repo, any_conclusion=True)
    reused = reused_run(
        runs, records, pr, tree, merge_tree, repo, this_run, head_sha.decode().strip()
    )
    if reused is None:
        return {}
    return {"lane": REUSED, "trusted_run": str(reused)}


def record(lane: str, rev: str, cwd: Path | None) -> str:
    """The workflow command `ci-ok` prints before its verdict (R12): a `ci-lane` notice
    holding `<lane> <code tree of rev> <git tree of rev>`, which GitHub attaches to the
    ci-ok check run. A lane it does not know, or a commit git cannot read, gives a warning
    instead: a run that recorded nothing is never trusted, so the next run takes its diff
    lane."""
    if lane not in LANES:
        return f"::warning title={NOTICE_TITLE}::no lane recorded: unknown lane {lane!r}\n"
    try:
        tree = code_tree(rev, cwd)
        merge_tree = _git_tree(rev, cwd) if tree is not None else ""
    except subprocess.CalledProcessError as exc:
        return (
            f"::warning title={NOTICE_TITLE}::no lane recorded: "
            f"git {' '.join(map(str, exc.cmd[1:2]))} {rev} failed (exit {exc.returncode})\n"
        )
    except OSError as exc:
        return f"::warning title={NOTICE_TITLE}::no lane recorded: git could not run: {exc}\n"
    if tree is None:
        return f"::warning title={NOTICE_TITLE}::no lane recorded: {NO_TREE}\n"
    return f"::notice title={NOTICE_TITLE}::{lane} {tree} {merge_tree}\n"


def landed_run(runs_json: object, this_run: int | str, sha: str) -> int | None:
    """The id of a run that already proved this sha, or None (R5).

    *runs_json* is a `GET repos/{repo}/actions/runs` payload. A run qualifies when it is
    this CI workflow (by `path`, which a workflow cannot rename; an `@<ref>` suffix, should
    GitHub ever report one, is ignored: review p2-r2), triggered by a push
    (`event`) to an `fr-queue/` branch (`head_branch`), finished `success` (every job,
    `ci-ok` included, succeeded or skipped by its own condition), ran on *sha* itself
    (`head_sha`, never trusting the query's filter alone), and is not this run.
    A payload of any other shape trusts nothing.
    """
    runs = runs_json.get("workflow_runs") if isinstance(runs_json, dict) else None
    if not isinstance(runs, list):
        return None
    for run in runs:
        if not isinstance(run, dict):
            continue
        if (
            str(run.get("path") or "").split("@", 1)[0] == CI_WORKFLOW
            and run.get("event") == "push"
            and str(run.get("head_branch") or "").startswith(QUEUE_BRANCH_PREFIX)
            and run.get("conclusion") == "success"
            and run.get("head_sha") == sha
            and isinstance(run.get("id"), int)
            and str(run["id"]) != str(this_run)
        ):
            return int(run["id"])
    return None


def landed_lane(sha: str, this_run: str, repo: str, *, runner: Runner) -> dict[str, str]:
    """`lane=landed` and the run it trusts, or `lane=full` when none qualifies or the
    forge cannot be read: a skip needs proof, and no answer is no proof."""
    argv = ["gh", "api", f"repos/{repo}/actions/runs?head_sha={sha}&event=push&per_page=100"]
    try:
        proc = runner(argv, capture_output=True, text=True, check=False)
    except OSError as exc:
        return {"lane": _fallback(f"gh could not run: {exc}")}
    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()
        return {
            "lane": _fallback(f"gh api exit {proc.returncode}: {err[-1] if err else 'no output'}")
        }
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        return {"lane": _fallback("gh api returned no JSON")}
    except TypeError:
        return {"lane": _fallback("gh api returned no JSON")}
    trusted = landed_run(payload, this_run, sha)
    if trusted is None:
        print(
            f"ci_lane: no successful fr-queue push run of {CI_WORKFLOW} on {sha}; full lane",
            file=sys.stderr,
        )
        return {"lane": FULL}
    return {"lane": LANDED, "trusted_run": str(trusted)}


# R17. The shard jobs the `full` lane must have run, and the only jobs the `light` lane
# may skip: the shards, `defer`, which runs only on the deferred lane (run-state-ci-cost
# R4), and `artifact-tests`, which runs only on the bookkeeping lane (R13). The classifier
# must succeed in every lane: without it there is no lane.
FULL_REQUIRED = ("collect", "test", "split-check", "coverage")
LIGHT_SKIPPABLE = frozenset(
    {"defer", "artifact-tests", "plan", "collect", "test", "split-check", "coverage"}
)
LIGHT_REQUIRED = ("scoped-tests",)
LANDED_REQUIRED = ("validate-artifacts",)
# R14. Every job the bookkeeping lane runs, the classifier aside.
BOOKKEEPING_REQUIRED = ("validate-artifacts", "docs-check", "site-build", "artifact-tests")
# R23. The reused lane runs no job but the classifier: ci-ok passes on classify's proof.
REUSED_REQUIRED: tuple[str, ...] = ()
CLASSIFIER = "classify"

# One row per lane that can pass: the jobs that must have succeeded, and the jobs that may
# be skipped (None: any job, by its own condition).
LANE_RULES: dict[str, tuple[tuple[str, ...], frozenset[str] | None]] = {
    FULL: (FULL_REQUIRED, None),
    LIGHT: (LIGHT_REQUIRED, LIGHT_SKIPPABLE),
    LANDED: (LANDED_REQUIRED, None),
    BOOKKEEPING: (BOOKKEEPING_REQUIRED, None),
    REUSED: (REUSED_REQUIRED, None),
}


def verdict(lane: str | None, needs: Mapping[str, Any]) -> tuple[bool, str]:
    """Whether `ci-ok` passes: (ok, one-line reason).

    *needs* is `toJSON(needs)`: `{job: {"result": ..., "outputs": {...}}}`. A failed or
    cancelled job fails every lane, and so does any result but success and skipped.
    Then `LANE_RULES` names, per lane, the jobs that must have succeeded and the jobs that
    may be skipped: `full`, `landed`, `bookkeeping` and `reused` any job by its own condition,
    `light` only `LIGHT_SKIPPABLE`. `deferred` never passes: its run is cancelled, and
    reaching this verdict means the cancel did not take (R4).
    """
    if lane == DEFERRED:
        # R4, R14: a deferred run must leave `ci-ok` not passed, whatever the jobs did.
        return False, "deferred lane: CI was not requested for this draft"
    if lane not in LANE_RULES:
        return False, f"no known lane ({lane!r}): the classify job did not choose one"
    results = {job: str((v or {}).get("result")) for job, v in needs.items()}
    bad = sorted(job for job, r in results.items() if r not in ("success", "skipped"))
    if bad:
        detail = ", ".join(f"{job}={results[job]}" for job in bad)
        return False, f"lane {lane}: {detail}"
    required, skippable = LANE_RULES[lane]
    missing = [job for job in (CLASSIFIER, *required) if results.get(job) != "success"]
    if skippable is not None:
        missing += sorted(
            job
            for job, r in results.items()
            if r == "skipped" and job not in skippable and job not in missing
        )
    if missing:
        return False, f"lane {lane}: did not run: {', '.join(missing)}"
    return True, f"lane {lane}: every needed job did what the lane asks"


def _verdict_from_env(env: Mapping[str, str]) -> tuple[bool, str]:
    try:
        needs = json.loads(env.get("NEEDS", ""))
    except ValueError:
        return False, "NEEDS is not JSON"
    if not isinstance(needs, dict):
        return False, "NEEDS is not a mapping of job results"
    lane = env.get("LANE")
    ok, reason = verdict(lane, needs)
    trusted = env.get("TRUSTED_RUN")
    if ok and trusted and lane in (LANDED, BOOKKEEPING, REUSED):
        reason += f"; {'reuses' if lane == REUSED else 'trusts'} run {trusted}"
    return ok, reason


def _emit(pairs: Mapping[str, str], env: Mapping[str, str]) -> None:
    lines = "".join(f"{key}={value}\n" for key, value in pairs.items())
    target = env.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(lines)
    sys.stdout.write(lines)


def _run_attempt(environ: Mapping[str, Any]) -> int:
    """`$GITHUB_RUN_ATTEMPT` (1 when unset). A value that is no positive number reads 0,
    said on stderr: an attempt this script cannot read is not a first attempt."""
    raw = str(environ.get("GITHUB_RUN_ATTEMPT") or "1").strip()
    if raw.isdigit() and int(raw) > 0:
        return int(raw)
    print(f"ci_lane: GITHUB_RUN_ATTEMPT {raw!r} is no attempt number", file=sys.stderr)
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    runner: Runner = subprocess.run,
) -> int:
    parser = argparse.ArgumentParser(prog="ci_lane.py")
    sub = parser.add_subparsers(dest="command", required=True)
    classify = sub.add_parser("classify", help="the lane of a pull request")
    classify.add_argument("--base", required=True)
    classify.add_argument("--pr", help="the PR number, read live to decide `deferred`")
    classify.add_argument("--repo", help="the base repository, <owner>/<repo>")
    classify.add_argument("--head-ref", help="the PR's head branch, to find its earlier runs")
    classify.add_argument("--merge-sha", help="the commit this run tests (default: $GITHUB_SHA)")
    classify.add_argument(
        "--head-sha", help="the PR head this run tests (default: the merge commit's 2nd parent)"
    )
    landed = sub.add_parser("landed", help="whether a push to main already landed green")
    landed.add_argument("--sha", required=True)
    landed.add_argument("--run", required=True)
    landed.add_argument("--repo", required=True)
    rec = sub.add_parser("record", help="the ci-lane notice ci-ok carries (R12)")
    rec.add_argument("--lane", required=True)
    rec.add_argument("--rev", required=True)
    sub.add_parser("verdict", help="whether ci-ok passes (reads LANE, NEEDS, TRUSTED_RUN)")
    args = parser.parse_args(argv)
    environ: Mapping[str, Any] = os.environ if env is None else env

    if args.command == "classify":
        if (
            args.pr
            and args.repo
            and pr_deferred(cwd or Path.cwd(), args.pr, args.repo, runner=runner)
        ):
            _emit({"lane": DEFERRED}, environ)
            return 0
        merge_sha = args.merge_sha or environ.get("GITHUB_SHA")
        if args.pr and args.repo and args.head_ref and merge_sha:
            found = bookkeeping_lane(
                args.repo,
                args.pr,
                args.head_ref,
                merge_sha,
                str(environ.get("GITHUB_RUN_ID") or ""),
                runner=runner,
                cwd=cwd,
                head_sha=args.head_sha,
                reuse=True,
                run_attempt=_run_attempt(environ),
            )
            if found:
                _emit(found, environ)
                return 0
        _emit({"lane": pull_request_lane(args.base, cwd=cwd, env=env)}, environ)
        return 0
    if args.command == "record":
        sys.stdout.write(record(args.lane, args.rev, cwd))
        return 0
    if args.command == "landed":
        _emit(landed_lane(args.sha, args.run, args.repo, runner=runner), environ)
        return 0
    if args.command == "verdict":
        ok, reason = _verdict_from_env(environ)
        print(("ci-ok: pass: " if ok else "ci-ok: FAIL: ") + reason)
        return 0 if ok else 1
    return 2  # pragma: no cover - argparse refuses an unknown command first


if __name__ == "__main__":
    raise SystemExit(main())
