#!/usr/bin/env python3
"""Turn pending change fragments into a bot release on `main`.

    scripts/release.py [--version X.Y.Z] [--dry-run]
    scripts/release.py prepare --out DIR [--version X.Y.Z] [--github-output FILE]
    scripts/release.py materialise --plan FILE --bundle FILE [--pin-base]
    scripts/release.py collect --out FILE
    scripts/release.py test-shard --plan FILE --group N --splits N --durations FILE --out FILE
    scripts/release.py publish --plan FILE --bundle FILE

Spec 2026-09-26-version-bump-churn §3.C, §3.E, §5, and 2026-10-14-exit-gates R20,
R25. Run by `release.yml` on every push to `main`, daily, and by hand through
`workflow_dispatch`.

Release gating (`compute`): while a PR merged since the last FINAL tag
(`vX.Y.Z` exactly) still waits on a post-merge gate (`waiting_prs`: a `gh` read here,
then `fr release status --from-json`, credential-free),
a run cuts a release candidate `vX.Y.Z-rc.N` (no fragment consumed, a GitHub
pre-release), or nothing when nothing installable changed since the newest RC tag or,
with no RC above it, the last final (spec 2026-11-08-sweep-fixes R16); once nothing
waits, the final `X.Y.Z` consumes the fragments. Versions parse through
`versions.Version`: an RC is `X.Y.ZrcN` on the Python surfaces, `X.Y.Z-rc.N` elsewhere.

0. The merge queue's hold (spec 2026-11-19-wave-merge-queue R17-R19). After the sync, the
   hold ref `refs/heads/fr-hold/queue` is fetched with plain git (no credential) and its
   commit message read (`fetch_hold`); `fr release status --from-json` judges it
   (`check_hold`, credential-free like the gate decision). While it is `open` and was
   refreshed within 24 hours the run cuts nothing, RC or final: a `--version` run is held
   too and prints how to clear the hold by hand. An older `open` hold is ignored with a
   warning; `drained`, `cleared` and no hold never hold. The LAST step of a run that
   finished, a release published or nothing to cut (`_finish_and_clear`), clears a
   `drained` hold whose parent, the drained `main`, this run's base contains: a leased push
   of a `cleared` commit, with the token the job already holds (`clear_hold`): the THIRD
   authenticated push beside the release commit's and the tag's (the hold's fetch stays
   credential-free). Every hold commit after the first is a merge whose first parent keeps
   its meaning and whose second is the hold it replaces, so each write is a fast-forward
   (the first parent is the one read). Only a run that finished (`EXIT_OK`) clears; a
   superseded run, a held one and a failed one (`EXIT_FLOOR`) clear nothing, and a clear
   that loses its lease leaves the newer queue's hold alone. `publish` reads the hold again
   before its push: one opened since `prepare` read it holds the release (nothing is pushed).

1. Fetch and reset to the **tip** of `origin/main`, so a run sees every
   fragment merged before it started.
2. Read `.changes/*.yaml` (`changes.load_pending`; an invalid one refuses the
   release rather than being skipped). The bump is the highest pending one; a
   `--version` override wins and must be above the current version. A version
   whose tag already exists (a manual tag) is bumped past, never re-tagged.
3. Refuse a stale `uv.lock` (`uv lock --check`), run `bump-version.py X.Y.Z`, `git rm`
   the fragments, and verify the staged diff touches nothing but `version_surfaces()`
   lines and those fragments: the commit is pushed with the `GITHUB_TOKEN`, so no CI ever
   runs on it. A release migrates and commits no artifact (spec 2026-12-09-quiet-cutover
   R27): a PR that moves a kind's version migrates its own artifacts, and a read across
   features migrates in memory, so a path below an artifact tree refuses.
   Commit `release: vX.Y.Z` as github-actions[bot], the summaries grouped by
   bump in the body.
4. Test the committed tree AT the new version, before the push. The diff check
   proves which lines changed, not how the code behaves at the new number;
   5.0.0 shipped refusing its own plans (gh#854) because the first commit to
   run at 5.0.0 was the untested release commit. A red suite refuses here, with
   `main` and the tags untouched.
5. Push, only if `origin/main` is still the commit the release was staged on.
   When it moved (or the push loses the race) the run is **superseded**: it
   pushes nothing and exits 0, because the push that moved main starts the
   Release run that recomputes from the new tip (spec 2026-11-01-ci-speed
   §3.D, R10). A run carrying `--version` exits non-zero instead, telling the
   operator to re-dispatch it: no later run carries the override. A refusal by
   branch protection still fails at once: the bot needs a bypass actor.
6. If the version has no `v` tag: check the `fr_version` floors changed since
   the previous tag (§3.E), create the annotated tag and the GitHub Release —
   notes are the release commit's body plus `--generate-notes` — and then, on
   a floor mismatch, open an issue and exit `EXIT_FLOOR`. Idempotent: a rerun
   finds the tag, or reads its notes from the release commit that made the
   version (`git log -1 -S<version> -- pyproject.toml`).

With no subcommand, steps 1-6 run in this one process, the suite unsharded (local
use and the unit tests). `release.yml` runs them as a job graph instead (spec
2026-11-01-ci-speed §3.D): `prepare` is steps 1-3 and writes `release-plan.json`
plus `staged.bundle` (or finishes there, `cut=false`, when there is nothing to
release); `collect` and six `test-shard` jobs each `materialise` the staged
commit, pinned to the plan's base, and run step 4 split six ways, credential-free;
`publish` is steps 5-6, after `scripts/split_check.py` proved the shards ran the
whole suite.

`--dry-run` reads the working tree as it is (no fetch, no reset), prints what
it would release, and writes nothing. Stdlib only; the bump, the lock check, the
staged-tree tests and `gh` are injectable (`Commands`) so tests never run real `uv` or `gh`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import changes  # noqa: E402
import floors  # noqa: E402
import installable  # noqa: E402
import version_surfaces as vs  # noqa: E402
from release_program import (  # noqa: E402  # the commit check and notes, shared (R56)
    ARTIFACT_ROOT,
    ARTIFACT_TREES,
    BOT_EMAIL,
    BOT_NAME,
    EXIT_REFUSED,
    GROUP_TITLES,
    RELEASE_PREFIX,
    ReleaseError,
    commit_body,
    release_diff_problems,
    verify_staged,
)
from versions import FINAL_RE, FINAL_TAG_RE, RC_TAG_RE, Version  # noqa: E402

__all__ = [  # re-exported for the old path's callers and tests
    "ARTIFACT_ROOT",
    "ARTIFACT_TREES",
    "BOT_EMAIL",
    "BOT_NAME",
    "EXIT_REFUSED",
    "GROUP_TITLES",
    "RELEASE_PREFIX",
    "ReleaseError",
    "commit_body",
    "release_diff_problems",
    "verify_staged",
]

REPO = Path(__file__).resolve().parent.parent
REMOTE = "origin"
BRANCH = "main"

EXIT_OK = 0
EXIT_SUPERSEDED = 2  # main moved under a run carrying --version: re-dispatch it
EXIT_FLOOR = 3  # tagged and released, but a floor names another release

# GH006 is classic branch protection, GH013 a ruleset (what `require ci-ok` is);
# `[remote rejected]` is any server-side decline, which a lost race never is — a
# non-fast-forward is refused client-side as a plain `[rejected]`.
_PROTECTED_MARKERS = (
    "GH006",
    "protected branch",
    "GH013",
    "repository rule violations",
    "[remote rejected]",
)
_RACE_MARKERS = ("non-fast-forward", "fetch first", "[rejected]")


# -- injectable commands ----------------------------------------------------


def _run_bump(repo: Path, new: str) -> None:
    subprocess.run(
        [sys.executable, str(repo / "scripts" / "bump-version.py"), new],
        cwd=repo,
        check=True,
        env=_credential_free_env(),  # it runs `uv sync` and the repo's own `fr`
    )


def _run_lock_check(repo: Path) -> str | None:
    r = subprocess.run(
        ["uv", "lock", "--check"],
        cwd=repo,
        capture_output=True,
        text=True,
        env=_credential_free_env(),  # resolving runs dependency build code
    )
    return None if r.returncode == 0 else (r.stderr or r.stdout).strip() or "uv lock --check failed"


def _run_gh(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], capture_output=True, text=True)


_FR_VERSION_PROBE = "import importlib.metadata as m; print(m.version('fr'))"
_TAIL_LINES = 30


_AUTH_ENV_VARS = (
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GH_ENTERPRISE_TOKEN",
    "GITHUB_ENTERPRISE_TOKEN",
    "FR_RELEASE_STATUS_TOKEN",  # release.yml's workflow token for the merged-PR read
)


def _credential_free_env() -> dict[str, str]:
    """The environment minus every forge credential: the staged test run reads none.

    The release token may be a ruleset bypass actor's, so nothing the suite (or
    a test it runs) executes may be able to read it (spec 2026-10-11 §F).
    """
    return {k: v for k, v in os.environ.items() if k not in _AUTH_ENV_VARS}


def _same_version(a: str, b: str) -> bool:
    """*a* and *b* name the same version in either spelling (`X.Y.ZrcN` is `X.Y.Z-rc.N`)."""
    try:
        return Version.parse(a) == Version.parse(b)
    except ValueError:
        return False


def _run_staged_tests(
    repo: Path, new: str, run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
) -> str | None:
    """The whole suite, in the locked env, with `fr` installed AT `new`: None when green.

    `uv run --locked` re-syncs the editable members from the bumped
    pyprojects, so the probe should report `new`. It is checked rather than
    assumed: a green suite at the old number is the gh#854 failure again.
    The full suite, not a curated "version-sensitive" subset: that list is
    the kind of literal that goes stale, which is how 5.0.0 broke.
    """
    # `-m ""`: this path keeps pyproject's addopts, whose `-m "not scenario"` would
    # leave the scenario tier out (spec 2026-11-19-local-suite-cost R5).
    return _probe_then_pytest(repo, new, ["-m", ""], run)


_UV_LOCKED = ["uv", "run", "--locked"]
# The release's shards and its collect job run with these options and no others, so
# `split_check.py` compares like with like (ci.yml's `collect` and `test` do the same).
SHARD_ADDOPTS = "addopts=--strict-markers"


def _probe_then_pytest(
    repo: Path,
    new: str,
    pytest_args: list[str],
    run: Callable[..., subprocess.CompletedProcess[str]],
) -> str | None:
    """The version probe, then pytest, both credential-free: None when green.

    A probe that reports any number but `new` refuses before pytest runs.
    """
    env = _credential_free_env()
    probe = run(
        [*_UV_LOCKED, "python", "-c", _FR_VERSION_PROBE],
        cwd=repo,
        capture_output=True,
        text=True,
        env=env,
    )
    installed = probe.stdout.strip()
    if probe.returncode != 0 or not _same_version(installed, new):
        return (
            f"the test env runs fr {installed or '(unknown)'}, not {new}; "
            f"refusing to test at the wrong number\n{probe.stderr.strip()}"
        ).strip()
    r = run(
        [*_UV_LOCKED, "pytest", "-q", "--no-cov", "-n", "auto", "-p", "no:cacheprovider"]
        + pytest_args,
        cwd=repo,
        capture_output=True,
        text=True,
        env=env,
    )
    if r.returncode == 0:
        return None
    return "\n".join(f"{r.stdout}\n{r.stderr}".strip().splitlines()[-_TAIL_LINES:])


def _run_shard_tests(
    repo: Path,
    new: str,
    *,
    group: int,
    splits: int,
    durations: Path,
    out: Path,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> str | None:
    """One of the release's shards (spec 2026-11-01-ci-speed §3.D): the probe, then
    group `group` of `splits`, split by the plan's durations file.

    The plan file is copied to `out` first: `--store-durations --clean-durations`
    rewrites the file it splits by, so `out` ends holding exactly the tests this
    shard ran, which `split_check.py` compares with `collect`.
    """
    out.write_text(durations.read_text())
    return _probe_then_pytest(
        repo, new, _shard_pytest_args(repo, group=group, splits=splits, out=out), run
    )


def _shard_pytest_args(repo: Path, *, group: int, splits: int, out: Path) -> list[str]:
    """The pytest options one shard runs with, beside `_collect_pytest_args`.

    Every path rides in `--opt=value` form and the rootdir is named. pytest picks
    its rootdir before pytest-split registers `--durations-path`, so a two-token
    `--durations-path <runner.temp>/x.json` reads as a test path: the rootdir
    becomes the common ancestor of the checkout and `runner.temp`, every nodeid
    gains an `<org>/<repo>/` prefix, and split-check sees nothing match (the
    first release cut by this job graph, run 41389896526).
    """
    return [
        *_collect_pytest_args(repo),
        "--splits",
        str(splits),
        "--group",
        str(group),
        "--splitting-algorithm",
        "least_duration",
        f"--durations-path={out}",
        "--store-durations",
        "--clean-durations",
    ]


def _collect_pytest_args(repo: Path) -> list[str]:
    """The pytest options `collect` lists the suite with (`--collect-only` aside):
    the shards' own prefix, so both name every test from the same rootdir."""
    return ["-o", SHARD_ADDOPTS, f"--rootdir={repo}"]


def _run_collect(
    repo: Path, out: Path, run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
) -> str | None:
    """What the release's shards must run between them, written to `out`: None when
    collection succeeded."""
    r = run(
        [*_UV_LOCKED, "pytest", *_collect_pytest_args(repo), "--collect-only", "-q"],
        cwd=repo,
        capture_output=True,
        text=True,
        env=_credential_free_env(),
    )
    out.write_text(r.stdout)
    if r.returncode == 0:
        return None
    return "\n".join(f"{r.stdout}\n{r.stderr}".strip().splitlines()[-_TAIL_LINES:])


STATUS_SCHEMA = 1
STATUS_TOKEN_VAR = "FR_RELEASE_STATUS_TOKEN"
MERGED_PR_LIMIT = 1000
"""`gh pr list --limit`: a read that returns this many may be truncated, so it refuses."""
MERGED_PR_FIELDS = (
    "number,title,url,mergedAt,headRefName,headRefOid,labels,isCrossRepository,headRepositoryOwner"
)


def _run_gh_read(args: list[str]) -> subprocess.CompletedProcess[str]:
    """A read-only `gh` call (the merged PRs and their labels). In release.yml it uses
    the workflow token (`FR_RELEASE_STATUS_TOKEN`, pull-requests read), not the app's."""
    env = dict(os.environ)
    if env.get(STATUS_TOKEN_VAR):
        env["GH_TOKEN"] = env[STATUS_TOKEN_VAR]
    return subprocess.run(["gh", *args], capture_output=True, text=True, env=env)


def _fr_status(
    repo: Path, facts: Path, run: Callable[..., subprocess.CompletedProcess[str]]
) -> tuple[dict[str, object] | None, str | None]:
    """`fr release status --from-json FACTS --json`: the schema-1 document, or why not.

    fr only decides here: release.py already read the forge, so fr runs with no forge
    credential at all (`_credential_free_env`, plus an empty gh config dir so no stored
    login is readable either), the same rule as the staged suite."""
    with tempfile.TemporaryDirectory(prefix="fr-release-gh-") as gh_config:
        env = {**_credential_free_env(), "GH_CONFIG_DIR": gh_config}
        r = run(
            [
                "uv",
                "run",
                "--locked",
                "fr",
                "release",
                "status",
                "--from-json",
                str(facts),
                "--json",
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            env=env,
        )
    if r.returncode != 0:
        return None, (r.stderr or r.stdout).strip() or f"exit {r.returncode}"
    try:
        doc = json.loads(r.stdout)
    except json.JSONDecodeError as exc:
        return None, f"not JSON: {exc}"
    if not isinstance(doc, dict) or doc.get("schema") != STATUS_SCHEMA:
        return None, f"no schema-{STATUS_SCHEMA} document in {r.stdout.strip()[:200]!r}"
    return doc, None


def _run_release_decide(
    repo: Path, facts: Path, run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
) -> list[dict[str, object]]:
    """`fr release status --from-json FACTS --json`'s `waiting` (exit-gates R21). Any
    failure refuses: an empty answer would cut a final."""
    doc, why = _fr_status(repo, facts, run)
    waiting = doc.get("waiting") if doc is not None else None
    if why is None and not isinstance(waiting, list):
        why = f"no schema-{STATUS_SCHEMA} `waiting` list in {json.dumps(doc)[:200]!r}"
    if why is not None:
        raise ReleaseError(
            "`fr release status --from-json` failed, so what still waits on a post-merge "
            f"gate is unknown; refusing to choose between an RC and the final:\n{why}"
        )
    assert isinstance(waiting, list)
    return waiting


def _run_protection(
    repo: Path, run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
) -> str | None:
    """Why the `fr-config` branch is not confirmed protected, None when it is (R21-R23, spec
    2026-12-09-quiet-cutover R55): release.py reads the branch's effective rules with the
    workflow token (`gh api`), and `fr release protection --from-json` judges them
    credential-free by the rule check fr itself uses. Anything that cannot be read or judged
    is a reason: quiet fragments are trusted only from a branch the forge protects."""
    slug = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if not slug:
        named = _run_gh_read(["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"])
        slug = named.stdout.strip() if named.returncode == 0 else ""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", slug):
        return "the repository's name cannot be read, so its rules cannot be asked"
    got = _run_gh_read(["api", f"repos/{slug}/rules/branches/fr-config"])
    if got.returncode != 0:
        return f"the branch's rules cannot be read: {(got.stderr or got.stdout).strip()[:200]}"
    with tempfile.TemporaryDirectory(prefix="fr-release-rules-") as tmp:
        path = Path(tmp) / "rules.json"
        path.write_text(got.stdout)
        gh_config = Path(tmp) / "gh"
        gh_config.mkdir()
        env = {**_credential_free_env(), "GH_CONFIG_DIR": str(gh_config)}
        r = run(
            ["uv", "run", "--locked", "fr", "release", "protection", "--from-json", str(path),
             "--json"],
            cwd=repo, capture_output=True, text=True, env=env,
        )  # fmt: skip
    try:
        doc = json.loads(r.stdout)
    except json.JSONDecodeError:
        return f"`fr release protection` gave no answer: {(r.stderr or r.stdout).strip()[:200]}"
    if doc.get("enforced") is True:
        return None
    return str(doc.get("reason") or "not enforced")


def _run_hold_decide(
    repo: Path, facts: Path, run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
) -> dict[str, object]:
    """The merge queue hold's verdict (R18): `fr release status --from-json`'s `held` (None
    or the scope and wave holding) and `warnings`. A failure refuses, never reads as free:
    a release that ran over an open hold would cut a half-landed wave."""
    doc, why = _fr_status(repo, facts, run)
    if doc is not None and ("held" not in doc or not isinstance(doc.get("warnings"), list)):
        why = f"no `held` verdict in {json.dumps(doc)[:200]!r}"
    if why is not None or doc is None:
        raise ReleaseError(
            "`fr release status --from-json` failed, so whether a merge queue holds the "
            f"release is unknown; refusing to release over it:\n{why}"
        )
    return {"held": doc["held"], "warnings": doc["warnings"]}


@dataclass
class Commands:
    """Everything release.py runs that is not git: swapped out by the tests."""

    bump: Callable[[Path, str], None] = _run_bump
    lock_check: Callable[[Path], str | None] = _run_lock_check
    gh: Callable[[list[str]], subprocess.CompletedProcess[str]] = _run_gh
    test: Callable[[Path, str], str | None] = _run_staged_tests
    gh_read: Callable[[list[str]], subprocess.CompletedProcess[str]] = _run_gh_read
    decide: Callable[[Path, Path], list[dict[str, object]]] = _run_release_decide
    hold_decide: Callable[[Path, Path], dict[str, object]] = _run_hold_decide
    shard: Callable[..., str | None] = _run_shard_tests
    collect: Callable[[Path, Path], str | None] = _run_collect
    protection: Callable[[Path], str | None] = _run_protection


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
    env = None if auth else _credential_free_env()
    r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise ReleaseError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r


def _out(repo: Path, *args: str) -> str:
    return _git(repo, *args).stdout


def _bot(*args: str) -> list[str]:
    return ["-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_EMAIL}", *args]


# -- the merge queue's hold ------------------------------------------------------
# Spec 2026-11-19-wave-merge-queue R17-R19, §G. A repo whose merge queue is landing a wave
# keeps `refs/heads/fr-hold/queue`: a commit whose message reads `fr-hold: <state> scope
# <scope-id> wave <N|-> opened <ISO> refreshed <ISO>`. While it is `open` (and fresh) this
# script cuts nothing; after a finished run whose base contains a `drained` hold's parent
# it clears the hold with a leased push.

HOLD_REF = "refs/heads/fr-hold/queue"
HOLD_LOCAL = "refs/fr-hold/queue"
CLEAR_COMMAND = "git push origin --delete fr-hold/queue"
_HOLD_RE = re.compile(
    r"^fr-hold: (open|drained|cleared) scope (\S+) wave (\d+|-) opened (\S+) refreshed (\S+)\s*$"
)


class ReleaseHeldError(Exception):
    """A merge queue's `open` hold holds the release: nothing is cut (R18)."""


@dataclass
class Hold:
    """The hold commit as read: *state* `open`, `drained` or `cleared`, the scope and wave
    that wrote it, its *parent* (the queue's base, or the drained `main`) and its sha."""

    sha: str
    parent: str
    state: str
    scope: str
    wave: int | None
    opened: str | None
    refreshed: str | None

    def facts(self) -> dict[str, object]:
        return asdict(self)


def parse_hold(sha: str, parent: str, message: str) -> Hold:
    """A hold from its commit message. A ref that is no hold message reads as an `open`
    hold of scope `unreadable`: it holds, until someone clears it."""
    first = message.strip().splitlines()[0] if message.strip() else ""
    m = _HOLD_RE.match(first)
    if m is None:
        return Hold(sha, parent, "open", "unreadable", None, None, None)
    state, scope, wave, opened, refreshed = m.groups()
    return Hold(sha, parent, state, scope, None if wave == "-" else int(wave), opened, refreshed)


class HoldReadError(ReleaseError):
    """The hold ref could not be read; *reason* is git's own words. `fetch_hold` words the
    refusal for a release that has not cut; `clear_hold` words its own, for one that has."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


def fetch_hold(repo: Path) -> Hold | None:
    """The hold ref, fetched with plain git and no credential (a public repo needs none),
    and its commit message read: `git ls-remote` gives only the sha. None when the remote
    has no such ref; any other failure refuses, because an unread hold may be open."""
    r = _git(
        repo, "fetch", "--quiet", "--no-tags", REMOTE, f"+{HOLD_REF}:{HOLD_LOCAL}", check=False
    )
    if r.returncode != 0:
        if "couldn't find remote ref" in r.stderr:
            _git(repo, "update-ref", "-d", HOLD_LOCAL, check=False)
            return None
        raise HoldReadError(
            f"cannot read the merge queue hold {HOLD_REF}: {r.stderr.strip()}; refusing to "
            "release over a hold that may be open",
            r.stderr.strip(),
        )
    sha = _rev(repo, HOLD_LOCAL)
    # the FIRST parent only: a write after the first is a merge whose second parent is the
    # hold it replaced (R17), and only the first has the meaning the checks read
    first = _git(repo, "rev-parse", "--verify", "--quiet", f"{sha}^1", check=False)
    parents = [first.stdout.strip()] if first.returncode == 0 else []
    message = _out(repo, "log", "-1", "--format=%B", sha)
    return parse_hold(sha, parents[0] if parents else "", message)


def check_hold(repo: Path, cmds: Commands) -> dict[str, object] | None:
    """R18: the hold's verdict, from `fr release status --from-json`: the `held` record
    (scope, wave, refreshed) when an `open`, fresh hold holds the release, else None. Its
    warnings are printed. Without a hold fr is not asked."""
    hold = fetch_hold(repo)
    if hold is None:
        return None
    with tempfile.TemporaryDirectory(prefix="fr-release-hold-") as tmp:
        path = Path(tmp) / "facts.json"
        path.write_text(json.dumps({"prs": [], "hold": hold.facts()}))
        verdict = cmds.hold_decide(repo, path)
    for warning in verdict.get("warnings") or []:  # type: ignore[attr-defined]
        print(f"warning: {warning}")
    held = verdict.get("held")
    return held if isinstance(held, dict) else None


def held_message(held: dict[str, object], override: str | None) -> str:
    wave = "between waves" if held.get("wave") is None else f"wave {held['wave']}"
    text = (
        f"held: the merge queue of scope {held.get('scope')} ({wave}) holds the release "
        f"(hold open, refreshed {held.get('refreshed') or 'at an unknown time'}); nothing is "
        "cut, RC or final. The drain of the queue releases it"
    )
    if override is not None:
        text += (
            f"\n  --version {override} is held too, and no later run carries it. To release "
            f"it anyway, clear the hold by hand ({CLEAR_COMMAND}) and re-dispatch: "
            f"gh workflow run release.yml -f version={override}"
        )
    return text


def clear_hold(repo: Path) -> None:
    """R17, R18: the last step of a FINISHED run (a release cut, or nothing to cut). When the
    hold reads `drained` and this run's base (HEAD) contains its parent, the drained `main`,
    push a `cleared` commit leased on the drained sha, so a newer queue's hold is never
    cleared. A hold whose parent this run did not see is left to the run its push starts.
    A superseded or failed run never reaches here."""
    try:
        hold = fetch_hold(repo)
    except HoldReadError as exc:  # l-errors-r13: the release already published: say so
        raise ReleaseError(
            f"release published; could not read the hold to clear it: {exc.reason}; clear it "
            "by re-running the release workflow (it clears a drained hold), or with "
            "`fr triage batch queue-retry`"
        ) from exc
    if hold is None or hold.state != "drained" or not hold.parent:
        return
    contained = _git(repo, "merge-base", "--is-ancestor", hold.parent, "HEAD", check=False)
    if contained.returncode != 0:
        print(
            f"the hold was drained at {hold.parent[:12]}, which this run's base does not "
            "contain: left for the run its push starts"
        )
        return
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    wave = "-" if hold.wave is None else str(hold.wave)
    message = (
        f"fr-hold: cleared scope {hold.scope} wave {wave} opened {hold.opened or now} "
        f"refreshed {now}"
    )
    tree = f"{hold.parent}^{{tree}}"
    # a merge: the first parent is the drained main, the second the hold it replaces, so the
    # push is a fast-forward and a remote that forbids non-fast-forward pushes takes it
    commit = _out(
        repo, *_bot("commit-tree", tree, "-p", hold.parent, "-p", hold.sha, "-m", message)
    ).strip()
    pushed = _git(
        repo, "push", "--quiet", f"--force-with-lease={HOLD_REF}:{hold.sha}", REMOTE,
        f"{commit}:{HOLD_REF}", check=False, auth=True,
    )  # fmt: skip
    if pushed.returncode == 0:
        print(f"cleared the merge queue hold (drained at {hold.parent[:12]})")
        return
    if "stale info" in pushed.stderr:
        print("the hold moved since it was read: not cleared (a newer queue owns it)")
        return
    raise ReleaseError(
        f"git push of the cleared hold failed: {pushed.stderr.strip()}; the release is done, "
        f"and the hold stays drained until a run clears it or you do ({CLEAR_COMMAND})"
    )


def sync_to_tip(repo: Path) -> None:
    """The tip of origin/main, and origin's tags exactly (a deleted tag is gone).

    Untracked files are left alone, never cleaned: `git add -A` would stage them
    and `verify_staged` then refuses, which beats deleting a human's work.
    """
    fetch_origin(repo)
    _git(repo, "checkout", "--quiet", "-B", BRANCH, f"{REMOTE}/{BRANCH}")
    _git(repo, "reset", "--quiet", "--hard", f"{REMOTE}/{BRANCH}")


def fetch_origin(repo: Path) -> str:
    """origin's main and its tags exactly (a deleted tag is gone); returns main's sha."""
    _git(repo, "fetch", "--quiet", "--force", "--prune", "--prune-tags", "--tags", REMOTE)
    return _rev(repo, f"refs/remotes/{REMOTE}/{BRANCH}")


def _rev(repo: Path, ref: str) -> str:
    return _out(repo, "rev-parse", "--verify", f"{ref}^{{commit}}").strip()


def tag_exists(repo: Path, version: str) -> bool:
    ref = f"refs/tags/{Version.parse(version).tag}"
    return _git(repo, "rev-parse", "-q", "--verify", ref, check=False).returncode == 0


def current_version(repo: Path) -> str:
    return next(s.value for s in vs.version_surfaces(repo) if s.file == vs.ROOT_PYPROJECT)


# -- what to release -----------------------------------------------------------


@dataclass
class Plan:
    current: str  # as the root pyproject spells it
    new: str | None  # semver-spelled; None: nothing to release
    bump: str | None
    fragments: list[changes.Fragment] = field(default_factory=list)  # consumed by it
    rc: bool = False
    pending: list[changes.Fragment] = field(default_factory=list)  # every pending one
    why: str = ""  # why there is nothing to release, or why an RC
    noop: str = ""  # R16's line, printed on its own: nothing installable changed
    fr_sha: str | None = None  # quiet: the one `fr` commit the fragments were read at (R55)
    facts: tuple[Version | None, str | None, list[dict[str, object]]] | None = None


def _tags(repo: Path, *extra: str) -> list[str]:
    return _out(repo, "tag", "--list", *extra, "v*").split()


def last_final(repo: Path, *, merged: bool = False) -> Version | None:
    """The newest final tag (`^v\\d+\\.\\d+\\.\\d+$` only: an RC tag never is the
    last final), by version; with *merged*, only tags HEAD contains."""
    extra = ("--merged", "HEAD") if merged else ()
    finals = [Version.from_tag(t) for t in _tags(repo, *extra) if FINAL_TAG_RE.match(t)]
    return max(finals) if finals else None


def _rcs_above(
    repo: Path, base: Version | None, *, merged: bool = False
) -> list[tuple[Version, str]]:
    """Every RC tag above *base*, oldest version first; with *merged*, only tags HEAD
    contains."""
    extra = ("--merged", "HEAD") if merged else ()
    rcs = [(Version.from_tag(t), t) for t in _tags(repo, *extra) if RC_TAG_RE.match(t)]
    return sorted((v, t) for v, t in rcs if base is None or v > base)


def _installable_changed(repo: Path, tag: str) -> bool:
    """Whether HEAD differs from *tag* in an installable path, credential-free.

    A failed diff refuses the run: read as "nothing changed" it would stop releases
    with every job green."""
    try:
        return installable.installable_changed(repo, tag, env=_credential_free_env())
    except (subprocess.CalledProcessError, OSError) as exc:
        detail = getattr(exc, "stderr", None) or str(exc)
        if isinstance(detail, bytes):
            detail = detail.decode(errors="replace")
        raise ReleaseError(
            f"cannot tell what changed since {tag}, and that is not the same as nothing: "
            f"{detail.strip()}"
        ) from None


_PR_SUBJECT_RE = re.compile(r"\(#(\d+)\)\s*$|^Merge pull request #(\d+)\b")


def logged_pr_dates(repo: Path, tag: Version) -> dict[int, str]:
    """The PR numbers `git log --first-parent <tag>..HEAD` names, each with the committer
    date of its newest commit: a squash merge's `(#N)` subject or a merge commit's
    `Merge pull request #N`; the release bot's own commits are skipped. Only the
    first-parent line: a commit inside a merge-committed branch is not a landing, and its
    `(#N)` is usually an issue ref, not a PR (gh#1333)."""
    out = _out(
        repo, "log", "--first-parent", f"refs/tags/{tag.tag}..HEAD", "--format=%an%x00%cI%x00%s"
    )
    dates: dict[int, str] = {}
    for line in out.splitlines():
        author, _, rest = line.partition("\x00")
        date, _, subject = rest.partition("\x00")
        if author == BOT_NAME or subject.startswith(RELEASE_PREFIX):
            continue
        m = _PR_SUBJECT_RE.search(subject)
        if m:
            dates.setdefault(int(m.group(1) or m.group(2)), date)  # newest first: keep it
    return dates


def logged_prs(repo: Path, tag: Version) -> set[int]:
    """The PR numbers the first-parent log names (see `logged_pr_dates`)."""
    return set(logged_pr_dates(repo, tag))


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
    """What waits on a post-merge gate cannot be known: the run cuts an RC (R20). Its text
    is `_safe_reason`'s: it may carry git or gh output."""

    def __init__(self, message: object) -> None:
        super().__init__(_safe_reason(message))


def _closed_unmerged(cmds: Commands, number: int, date: str) -> dict[str, object] | str:
    """PR *number* as `gh pr list --state merged` would carry it, when the forge reports it
    CLOSED with no `mergedAt` (a push landing GitHub did not mark merged, gh#1705): dated by
    its first-parent commit. Otherwise a short reason string, for the message that names
    the PR still missing."""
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
    return {**view, "mergedAt": date}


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
    """Whether *login* is no bot and holds write, maintain or admin on *slug*."""
    if login not in seen:
        if not login or login.endswith("[bot]"):
            seen[login] = False
        else:
            got = _gh_json(cmds, ["api", f"repos/{slug}/collaborators/{login}/permission"])
            seen[login] = isinstance(got, dict) and got.get("permission") in _WRITE
    return seen[login]


_OPS_PRE_MARKER_RE = re.compile(
    r"<!-- (?:fr:gate-pass ops-pre|fr-queue:release) head=(?P<head>[0-9a-f]+) "
    r"patch-id=[0-9a-f]* -->"
)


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
        heads = [
            m.group("head")
            for c in comments
            if isinstance(c, dict)
            and (m := _OPS_PRE_MARKER_RE.match(str(c.get("body") or "").lstrip()))
            and _writes(cmds, slug, str((c.get("user") or {}).get("login") or ""), seen)
        ]
    except (ValueError, TypeError, AttributeError) as exc:  # JSONDecodeError is a ValueError
        raise GateStateUnknownError(
            f"PR #{number}'s ops-pre pass could not be verified: {exc}"
        ) from None
    if not heads:
        return False
    verified = heads[-1]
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


def gate_passes_vouched(
    cmds: Commands, slug: str, pr: dict[str, object], seen: dict[str, bool] | None = None
) -> list[str]:
    """Review t8-a2 (`fr.triage.ops_pre_pass.vouched_passes`): merged *pr*'s post-merge pass
    labels whose newest event added them and was by a write-access, non-bot account. A read
    that fails raises `GateStateUnknownError` with its text: unknown, never "passed"."""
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
            mine = [e for e in flat if isinstance(e, dict)
                    and e.get("event") in ("labeled", "unlabeled")
                    and (e.get("label") or {}).get("name") == label]  # fmt: skip
            if not mine or mine[-1].get("event") != "labeled":
                continue
            login = str((mine[-1].get("actor") or {}).get("login") or "")
            if _writes(cmds, slug, login, seen):
                out.append(label)
    except (ValueError, TypeError, AttributeError) as exc:  # JSONDecodeError is a ValueError
        raise GateStateUnknownError(
            f"PR #{number}'s gate passes could not be verified: {exc}"
        ) from None
    return out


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
    """`(last final tag, its date, every PR merged since)`, cross-checked against the git
    log; raises `GateStateUnknownError` (the read is the gate's and quiet fragments' one)."""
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
    if tag is not None:
        read = {int(p["number"]) for p in prs if isinstance(p.get("number"), int)}
        logged = logged_pr_dates(repo, tag)
        missing = sorted(set(logged) - read)
        why: dict[int, str] = {}
        for n in list(missing):  # R7, gh#1704: a landing the forge closed unmerged still landed
            landed = _closed_unmerged(cmds, n, logged[n])
            if isinstance(landed, str):
                why[n] = landed
            else:
                prs.append(landed)
                missing.remove(n)
        if missing:
            names = ", ".join(f"#{n} ({why[n]})" for n in missing)
            raise GateStateUnknownError(
                f"the merged-PR read misses {names}, merged since {tag.tag}"
            )
    # R29c (review p3-r4): an `ops-pre` pass counts only once verified; unverified is held
    passing = [p for p in prs if any(
        (x.get("name") if isinstance(x, dict) else x) in OPS_PRE_PASS_LABELS
        for x in p.get("labels") or [])]  # type: ignore[union-attr]  # fmt: skip
    slug = _repo_slug(cmds) if passing else ""
    if passing and not slug:  # lens l-errors-r1: nothing verified is unknown, never "held"
        raise GateStateUnknownError(
            "the repo's OWNER/NAME could not be read, so no ops-pre pass could be verified"
        )
    for p in passing:
        if ops_pre_pass_verified(cmds, slug, p, repo):
            p["opsPrePass"] = "verified"
    # t8-a2: a post-merge pass counts only once vouched for (`passesVouched`, which
    # `fr release status --from-json` reads); none recorded is no pass
    vouching = [p for p in prs if _post_merge_passes(p)]
    slug = slug or (_repo_slug(cmds) if vouching else "")
    if vouching and not slug:
        raise GateStateUnknownError(
            "the repo's OWNER/NAME could not be read, so no gate pass could be verified"
        )
    seen: dict[str, bool] = {}
    for p in vouching:
        p["passesVouched"] = gate_passes_vouched(cmds, slug, p, seen)
    return tag, since, prs


def waiting_prs(
    repo: Path,
    cmds: Commands,
    facts_read: tuple[Version | None, str | None, list[dict[str, object]]] | None = None,
) -> list[dict[str, object]]:
    """What still waits on a post-merge gate (exit-gates R20, R21); raises `GateStateUnknownError`.

    release.py does the credentialed forge read itself (`cmds.gh_read`: every PR merged
    into main since the last final tag, with its labels), checks it covers every PR the
    git log names since that tag (the search index lags), writes the facts to a temp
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


def _final_plan(repo: Path, current: str, override: str, plan: Plan) -> Plan:
    if not FINAL_RE.match(override):
        raise ReleaseError(f"--version {override!r} is not X.Y.Z")
    if Version.parse(override) <= Version.parse(current):
        raise ReleaseError(f"--version {override} must be above the current version {current}")
    if tag_exists(repo, override):
        raise ReleaseError(f"--version {override}: tag v{override} already exists")
    plan.new, plan.fragments = override, plan.pending
    return plan


FR_COMMIT_RE = re.compile(r"^fr-commit: ([0-9a-f]{40})\s*$", re.MULTILINE)


def recorded_fr_commit(repo: Path) -> str | None:
    """The `fr-commit:` trailer of HEAD, None when HEAD carries none: a rerun of a release that
    was pushed but not tagged reads its fragments there (R55). A trailer is a record only on a
    release commit the bot made (author and committer `BOT_NAME`, p5-sec-5) whose diff
    against its first parent is a release's own (`release_diff_problems`, p5-r7: names are
    free); on any other commit it is refused, never read and never ignored."""
    message = _out(repo, "log", "-1", "--format=%B", "HEAD")
    found = FR_COMMIT_RE.search(message)
    if found is None:
        return None
    names = _out(repo, "log", "-1", "--format=%an%n%cn%n%P", "HEAD").split("\n")
    why = None
    if [n.strip() for n in names[:2]] != [BOT_NAME, BOT_NAME]:
        why = f"it was not made by {BOT_NAME}"
    elif not message.startswith(RELEASE_PREFIX) or len(names[2].split()) != 1:
        why = "it is no single-parent `release: v` commit"
    else:
        new = Version.parse(current_version(repo)).semver
        parent = _git(repo, "show", "HEAD^1:pyproject.toml", check=False).stdout
        old = tomllib.loads(parent).get("project", {}).get("version") if parent else None
        bad = (
            [f"{vs.ROOT_PYPROJECT} (unreadable at HEAD^1)"]
            if not isinstance(old, str)
            else release_diff_problems(repo, old, new, set(), "HEAD")
        )
        if bad:
            why = "its diff is not a release's own: " + ", ".join(bad[:5])
    if why is not None:
        raise ReleaseError(
            f"HEAD carries an fr-commit trailer, but it is not a release commit ({why}); "
            "refusing to read fragments at the commit it names"
        )
    return found.group(1)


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


def quiet_fragments(
    repo: Path, cmds: Commands
) -> tuple[list[changes.Fragment], str, tuple[Version | None, str | None, list[dict[str, object]]]]:
    """Under quiet (R55): the fragments of the PRs merged since the last final tag, each read
    at ONE `fr` commit (the one HEAD's release commit records, else `origin/fr`'s tip). A PR
    with none contributes nothing and is named. A read that fails refuses the release."""
    try:
        facts = merged_facts(repo, cmds)
    except GateStateUnknownError as exc:
        raise ReleaseError(
            f"the merged PRs cannot be read, so their change fragments cannot be found: {exc}"
        ) from None
    tip = _git(repo, "rev-parse", "--verify", "-q", "refs/remotes/origin/fr^{commit}", check=False)
    if tip.returncode != 0:
        raise ReleaseError("this repo is quiet but origin/fr is not fetched: `git fetch origin fr`")
    sha = recorded_fr_commit(repo)
    if sha is None:
        sha = tip.stdout.strip()
    else:
        ancestor = _git(
            repo, "merge-base", "--is-ancestor", sha, "refs/remotes/origin/fr", check=False
        )
        if ancestor.returncode != 0:
            raise ReleaseError(
                f"the release commit at HEAD records fr-commit {sha}, which is not on origin/fr: "
                "refusing to read fragments anywhere else"
            )
    try:
        found, missing = changes.load_released(
            repo, facts[2], sha, lambda head: merged_from_head(cmds, head)
        )
    except changes.FragmentError as exc:
        raise ReleaseError(f"invalid fragment, refusing to release over it — {exc}") from None
    except changes.GitReadError as exc:
        raise ReleaseError(f"the change fragments on origin/fr could not be read: {exc}") from None
    for label in missing:
        print(f"no change fragment: {label} contributes nothing to the release")
    return found, sha, facts


def compute(repo: Path, override: str | None, cmds: Commands | None = None) -> Plan:
    """The release the working tree asks for (exit-gates R20); raises on an invalid
    fragment or override, or when what waits cannot be read.

    1. Some PR merged since the last final tag still waits on a post-merge gate, or
       what waits is unknown (`waiting_prs`): an RC `X.Y.Z-rc.N` that consumes no
       fragment, unless nothing installable (`installable.is_installable`) changed since
       the newest RC tag above the last final or, with no RC, the last final. Then
       nothing, and `Plan.noop` says so: a housekeeping merge, or one landing only a
       fragment, even a major bump, cuts no RC (sweep-fixes R16, amending exit-gates
       R20). With no tag to compare against, the RC is cut. A failed diff refuses.
    2. Nothing waits, and HEAD is an RC or fragments are pending: the final `X.Y.Z`,
       consuming the fragments, whether or not anything installable changed (R18).
    3. Otherwise nothing. `--version` releases exactly that final, ungated.

    `X.Y.Z` is the last final plus the highest pending bump; `N` is one past the
    newest `vX.Y.Z-rc.*`. What waits is asked only when a release is possible.
    """
    cmds = cmds or Commands()
    fr_sha: str | None = None
    facts = None
    if changes.is_quiet(repo):  # R55: fragments live on `fr`; nothing is deleted
        unprotected = cmds.protection(repo)  # p5-sec-6: never trust an unprotected branch
        if unprotected is not None:
            raise ReleaseError(
                "this repo is quiet, but the `fr-config` branch (the switch, and so the trust "
                f"in `fr`) is not confirmed protected: {unprotected}\n"
                "  fix: protect fr-config with a ruleset requiring an approved pull request "
                "(blocking force-push and deletion)"
            )
        fragments, fr_sha, facts = quiet_fragments(repo, cmds)
    else:
        try:
            fragments = changes.load_pending(repo)
        except changes.FragmentError as exc:
            raise ReleaseError(f"invalid fragment, refusing to release over it — {exc}") from None
    current = current_version(repo)
    head = Version.parse(current)
    bump = changes.aggregate(fragments)
    plan = Plan(current, None, bump, pending=fragments, fr_sha=fr_sha, facts=facts)
    if override is not None:
        return _final_plan(repo, current, override, plan)
    if bump is None and not head.is_rc:
        plan.why = "no pending fragments"
        return plan
    base = last_final(repo)
    final_tag = base.tag if base is not None else None
    if base is None:
        if head.is_rc:
            raise ReleaseError(
                f"HEAD is the RC {head} but no final tag vX.Y.Z exists to base it on"
            )
        base = head
    target = base.bumped(bump) if bump is not None else head.final
    while bump is not None and tag_exists(repo, target.semver):
        target = target.bumped(bump)  # a manual tag: bump past it, never re-tag
    try:
        waiting = waiting_prs(repo, cmds, plan.facts)
        reason = ""
        if waiting:
            numbers = ", ".join(f"#{w.get('number')}" for w in waiting)
            reason = f"{numbers} still wait on a post-merge gate"
    except (
        GateStateUnknownError
    ) as exc:  # R20: an unknown gate state degrades to an RC, never a final
        reason = f"what waits on a post-merge gate is unknown ({exc})"
    if not reason:
        plan.new, plan.fragments = target.semver, fragments
        return _not_backwards(plan, head)
    rcs = _rcs_above(repo, base)
    # Compare with an RC HEAD contains: a tag on a sibling commit has a tree that
    # always differs, so every run would cut another RC (gh#1393). The number still
    # counts every RC tag, so a sibling's number is never reused.
    on_line = _rcs_above(repo, base, merged=True)
    since = on_line[-1][1] if on_line else final_tag
    if since is not None and not _installable_changed(repo, since):
        plan.why, plan.noop = reason, f"nothing installable changed since {since}: no release"
        return plan
    n = 1 + max((v.rc or 0 for v, _ in rcs if v.final == target), default=0)
    plan.new, plan.rc, plan.why = target.with_rc(n).semver, True, reason
    return _not_backwards(plan, head)


def _not_backwards(plan: Plan, head: Version) -> Plan:
    """A release never moves the version backwards, or re-cuts HEAD's own (p7-r1, r6):
    a computed version at or below HEAD's releases nothing, and `finish` then tags HEAD
    if its tag is missing (a failed tag push)."""
    assert plan.new is not None
    if Version.parse(plan.new) > head:
        return plan
    plan.why = (
        f"the computed release {plan.new} is not above HEAD's {head.semver} "
        "(a fragment removed since HEAD's RC, or HEAD's tag push failed); "
        "releasing nothing new"
    )
    plan.new, plan.rc, plan.fragments = None, False, []
    return plan


# -- the release commit ----------------------------------------------------------


def make_release_commit(repo: Path, plan: Plan, cmds: Commands) -> None:
    assert plan.new is not None
    stale = cmds.lock_check(repo)
    if stale is not None:
        raise ReleaseError(
            f"uv.lock is stale, refusing to release (a re-resolve would ride a commit no CI runs): "
            f"{stale}\n  fix: run `uv lock` in a PR"
        )
    cmds.bump(repo, plan.new)
    if plan.fr_sha is None:  # under quiet nothing is deleted: the fragments are on `fr`
        for f in plan.fragments:
            _git(repo, "rm", "--quiet", "--", f.path.relative_to(repo).as_posix())
    _git(repo, "add", "-A")
    verify_staged(repo, plan.current, plan.new, plan.fragments if plan.fr_sha is None else [])
    message = [f"{RELEASE_PREFIX}{plan.new}"]
    body = commit_body(plan.fragments)
    if plan.rc:  # an RC consumes nothing; its notes name what it previews
        lead = f"Release candidate: {plan.why}."
        pending = commit_body(plan.pending)
        body = f"{lead}\n\n{pending}" if pending else lead
    if body:
        message += ["-m", body]
    if plan.fr_sha is not None:
        message += ["-m", f"fr-commit: {plan.fr_sha}"]
    _git(repo, *_bot("commit", "--quiet", "--cleanup=verbatim", "-m", *message))


def push(repo: Path) -> str:
    """Push HEAD to main: 'ok', 'race', or raise on a protection refusal / other error."""
    r = _git(
        repo, "push", "--porcelain", REMOTE, f"HEAD:refs/heads/{BRANCH}", check=False, auth=True
    )
    if r.returncode == 0:
        return "ok"
    reply = f"{r.stdout}\n{r.stderr}"
    if any(m.lower() in reply.lower() for m in _PROTECTED_MARKERS):
        raise ReleaseError(
            "the push to main was refused by branch protection, not lost to a race: the "
            "release commit does not carry the required ci-ok yet, so only an identity the "
            "'require ci-ok' ruleset lets through may push it (never one on 'protect main'): "
            "this repo's own super-fr-release app, which pushes when the repo variable "
            "FR_AUTOMATION_APP_ID is set (scripts/setup-release-app.sh sets both). Under "
            "`queue.release: train` the wave driver lands the release as a train's tip that CI "
            "tested, and release.yml only tags it (docs/merge-protection.md).\n" + reply.strip()
        )
    if any(m in reply for m in _RACE_MARKERS):
        return "race"
    raise ReleaseError(f"git push failed:\n{reply.strip()}")


def check_staged_suite(repo: Path, new: str, cmds: Commands) -> None:
    """Refuse the release when the suite is red at `new`; the commit is still local."""
    print(f"testing the staged tree at {new} before the push")
    failure = cmds.test(repo, new)
    if failure is not None:
        raise ReleaseError(
            f"the suite is red at {new}; refusing to push, tag or publish "
            f"(main and the tags are untouched):\n{failure}\n"
            f"  fix: land a PR that makes the suite pass at {new}; the next push to main "
            f"retries the release"
        )


PLAN_FILE = "release-plan.json"
BUNDLE_FILE = "staged.bundle"


@dataclass
class Staged:
    """A staged release commit, handed from `prepare` to the jobs that test and push it."""

    version: str
    rc: bool
    override: str | None
    base_sha: str  # origin/main when the release was staged: the only commit it may land on
    staged_sha: str  # the release commit; every shard tests exactly this
    fragments: list[str]  # repo-relative, consumed by it

    def write(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2) + "\n")

    @classmethod
    def read(cls, path: Path) -> Staged:
        try:
            return cls(**json.loads(path.read_text()))
        except (OSError, ValueError, TypeError) as exc:
            raise ReleaseError(f"cannot read the release plan {path}: {exc}") from None


def prepare(
    repo: Path, override: str | None, cmds: Commands, out: Path | None = None
) -> Staged | None:
    """Steps 1-3: the release commit, staged locally and never pushed; None when there
    is nothing to release. With `out`, writes the plan and the bundle the other jobs
    materialise (spec 2026-11-01-ci-speed §3.D)."""
    sync_to_tip(repo)
    held = check_hold(repo, cmds)
    if held is not None:  # R18: nothing is cut while a queue's hold is open
        if override is not None:
            raise ReleaseError(held_message(held, override))
        print(held_message(held, None))
        raise ReleaseHeldError
    base = _rev(repo, "HEAD")
    plan = compute(repo, override, cmds)
    if plan.new is None:
        if plan.noop:
            print(plan.why)
            print(plan.noop)
        elif plan.why:
            print(f"nothing to release: {plan.why}")
        return None
    if plan.rc:
        print(f"release candidate: {plan.why}")
    make_release_commit(repo, plan, cmds)
    staged = Staged(
        version=plan.new,
        rc=plan.rc,
        override=override,
        base_sha=base,
        staged_sha=_rev(repo, "HEAD"),
        fragments=[_fragment_name(repo, f) for f in plan.fragments],
    )
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        staged.write(out / PLAN_FILE)
        bundle = out / BUNDLE_FILE
        _git(repo, "bundle", "create", "--quiet", str(bundle), f"{base}..refs/heads/{BRANCH}")
    print(f"staged {RELEASE_PREFIX}{staged.version} at {staged.staged_sha} on {base}")
    return staged


def _fragment_name(repo: Path, fragment: changes.Fragment) -> str:
    """A fragment's name in the staged plan: under `.changes/`, or its path on `fr`."""
    path = fragment.path
    return path.relative_to(repo).as_posix() if path.is_absolute() else path.as_posix()


def materialise(repo: Path, staged: Staged, bundle: Path, *, pin_base: bool) -> None:
    """Check out the staged commit from the bundle, refusing any other commit; with
    `pin_base`, point `origin/main` at the plan's base so tests reading it (the
    unarchived-plans tripwire) judge the base the release pushes onto."""
    _git(repo, "fetch", "--quiet", str(bundle), f"refs/heads/{BRANCH}")
    head = _rev(repo, "FETCH_HEAD")
    if head != staged.staged_sha:
        raise ReleaseError(
            f"the bundle's head {head} is not the plan's staged_sha {staged.staged_sha}; "
            "refusing to test or push a commit the release did not stage"
        )
    _git(repo, "checkout", "--quiet", "--detach", staged.staged_sha)
    if pin_base:
        _git(repo, "update-ref", f"refs/remotes/{REMOTE}/{BRANCH}", staged.base_sha)
    print(f"materialised {staged.staged_sha} (base {staged.base_sha})")


def check_materialised(repo: Path, staged: Staged) -> None:
    """Refuse unless HEAD is the plan's staged commit and `origin/main` is pinned to
    its base: the suite jobs test exactly what `publish` pushes, onto what it lands on."""
    head = _rev(repo, "HEAD")
    if head != staged.staged_sha:
        raise ReleaseError(
            f"HEAD is {head}, not the plan's staged_sha {staged.staged_sha}; run "
            "`materialise --pin-base` first, refusing to test a commit the release did not stage"
        )
    pinned = _git(repo, "rev-parse", "--verify", f"refs/remotes/{REMOTE}/{BRANCH}", check=False)
    if pinned.stdout.strip() != staged.base_sha:
        raise ReleaseError(
            f"{REMOTE}/{BRANCH} is {pinned.stdout.strip() or '(missing)'}, not the plan's "
            f"base_sha {staged.base_sha}; run `materialise --pin-base` first, refusing to "
            "judge the staged commit against a base it does not land on"
        )


def _superseded(staged: Staged, tip: str) -> int:
    """R10: main moved, so a later run releases from the new tip; nothing is pushed."""
    print(f"superseded: main moved to {tip}")
    if staged.override is None:
        return EXIT_OK
    raise ReleaseError(
        f"superseded: main moved to {tip} under the release of --version "
        f"{staged.override}, and no later run carries the override\n"
        f"  re-dispatch: gh workflow run release.yml -f version={staged.override}",
        EXIT_SUPERSEDED,
    )


def publish(repo: Path, staged: Staged, cmds: Commands) -> int:
    """Steps 5-6 for the commit checked out at HEAD: push it only onto the base it
    was staged on, then tag and release it. A protection refusal raises (`push`)."""
    tip = fetch_origin(repo)
    if tip == staged.staged_sha:
        # A rerun after a push that landed and a `finish` that failed: tag it.
        print(f"{RELEASE_PREFIX}{staged.version} is already on main; finishing it")
        return _finish_and_clear(repo, cmds)
    if tip != staged.base_sha:
        return _superseded(staged, tip)  # a superseded run clears nothing (R18)
    held = check_hold(repo, cmds)  # a hold opened during the suite holds the release too
    if held is not None:
        print(held_message(held, None))
        print(f"{RELEASE_PREFIX}{staged.version} was staged before the hold opened: "
              "nothing is pushed")  # fmt: skip
        return EXIT_OK
    if push(repo) == "race":
        return _superseded(staged, fetch_origin(repo))
    kind = "an RC, no fragment consumed" if staged.rc else f"{len(staged.fragments)} fragment(s)"
    print(f"pushed {RELEASE_PREFIX}{staged.version} ({kind})")
    return _finish_and_clear(repo, cmds)


def _finish_and_clear(repo: Path, cmds: Commands) -> int:
    """`finish`, then, as the last step of a run that FINISHED (`EXIT_OK`: a release published,
    or nothing to cut), clear a drained hold its base covers (R17, R18). A run `finish`
    reports as failed (`EXIT_FLOOR`: tagged and released, but a floor names another release)
    clears nothing, and a failure in `finish` raises past the clear."""
    code = finish(repo, cmds)
    if code == EXIT_OK:
        clear_hold(repo)
    return code


def release_to_main(repo: Path, override: str | None, cmds: Commands) -> int:
    """Steps 1-6 in one process: prepare, one unsharded suite, publish."""
    try:
        staged = prepare(repo, override, cmds)
    except ReleaseHeldError:
        return EXIT_OK
    if staged is None:
        return _finish_and_clear(repo, cmds)
    check_staged_suite(repo, staged.version, cmds)
    return publish(repo, staged, cmds)


# -- tag, notes, floors ----------------------------------------------------------


FR_TRAILERS_RE = re.compile(
    r"^(?:fr-commit|last-final|waited|asked): .*$\n?|^fr-queue-v1: \{.*\}\n*\Z", re.MULTILINE
)


def release_notes(repo: Path, version: str) -> str:
    """The body of the `release: vX.Y.Z[-rc.N]` commit that made `version`, with every fr
    trailer stripped (review p10-r6), or '' if none did. Read from the commit the tag names
    when that is the release commit (a train can make two commits of one subject); else the
    newest commit of its exact subject: an RC and its final share the `X.Y.Z` substring."""
    v = Version.parse(version)
    subject = f"{RELEASE_PREFIX}{v.semver}"
    tagged = _git(repo, "rev-parse", "--verify", "-q", f"refs/tags/{v.tag}^{{commit}}",
                  check=False)  # fmt: skip
    if tagged.returncode == 0:
        found, _, body = _out(repo, "log", "-1", "--format=%s%x00%b",
                              tagged.stdout.strip()).partition("\x00")  # fmt: skip
        if found.strip() == subject:
            return FR_TRAILERS_RE.sub("", body).strip()
        # release.py's own rerun tags HEAD, which a later commit may be: found by subject
    log = _out(repo, "log", "--fixed-strings", f"--grep={subject}", "--format=%s%x00%b%x1e")
    for entry in log.split("\x1e"):
        found, _, body = entry.strip("\n").partition("\x00")
        if found.strip() == subject:
            return FR_TRAILERS_RE.sub("", body).strip()
    return ""


def previous_tag(repo: Path) -> str | None:
    """The newest FINAL tag HEAD contains (`^v\\d+\\.\\d+\\.\\d+$`); RC tags never count."""
    found = last_final(repo, merged=True)
    return found.tag if found is not None else None


def floor_mismatches(repo: Path, version: str) -> list[str]:
    """§3.E: every floor added since the previous final tag newer than it must name
    `version`, a final: at an RC, the final it precedes (R26 lets the RC through)."""
    prev = previous_tag(repo)
    if prev is None:
        return []
    base = prev.removeprefix("v")
    changed = _out(repo, "diff", "--name-only", "--no-renames", prev, "HEAD").splitlines()
    bad: list[str] = []
    for path in changed:
        if not floors.is_floor_path(path) or not (repo / path).exists():
            continue
        before = _git(repo, "show", f"{prev}:{path}", check=False)
        old = before.stdout if before.returncode == 0 else None
        for floor in floors.new_floors(old, (repo / path).read_text()):
            if not floors.lower_bound_ok(floor.lower, base, version):
                bad.append(f"{path}:{floor.line}: >={floor.lower} should be >={version}")
    return bad


def tag_and_release(repo: Path, version: str, cmds: Commands) -> None:
    """The annotated tag and the GitHub Release, exactly as auto-tag.yml made them; an RC
    is published as a GitHub pre-release (R20)."""
    tag = Version.parse(version).tag
    _git(repo, *_bot("tag", "-a", tag, "-m", tag))
    pushed = _git(repo, "push", "--quiet", REMOTE, f"refs/tags/{tag}", auth=True, check=False)
    if pushed.returncode != 0 and not _remote_tag_is_head(repo, tag):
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
    tag = Version.parse(version).tag
    args = ["release", "create", tag, "--title", tag]
    notes = release_notes(repo, version)
    if notes:
        args += ["--notes", notes]
    if Version.parse(version).is_rc:
        args.append("--prerelease")
    args += ["--generate-notes", "--target", _rev(repo, f"refs/tags/{tag}")]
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


def file_floor_issue(version: str, bad: list[str], cmds: Commands) -> None:
    title = f"release v{version}: an fr_version floor names a different release"
    body = "\n".join(
        [
            f"`release.py` tagged v{version}, but these floors, added since the previous "
            "tag, name an unreleased version other than the one that shipped them:",
            "",
            *(f"- `{b}`" for b in bad),
            "",
            f"Fix: a patch PR setting each lower bound to `>={version}` "
            "(spec 2026-09-26-version-bump-churn §3.E).",
        ]
    )
    r = cmds.gh(["issue", "create", "--title", title, "--body", body])
    if r.returncode != 0:
        print(f"could not open the floor issue: {r.stderr.strip()}", file=sys.stderr)


def finish(repo: Path, cmds: Commands) -> int:
    """Step 6: tag the current version if it is untagged; the floor check rides along.
    A tag with no GitHub Release (the create failed after the tag push) gets its
    Release here, on the next run (gh#1290)."""
    version = Version.parse(current_version(repo)).semver
    if tag_exists(repo, version):
        tag = Version.parse(version).tag
        if release_exists(tag, cmds):
            print(f"{tag} is already tagged and released; nothing to do")
            return EXIT_OK
        print(f"{tag} is tagged but has no GitHub Release; creating it")
        create_release(repo, version, cmds)
        print(f"released {tag}")
        return EXIT_OK
    bad = floor_mismatches(repo, Version.parse(version).final.semver)
    tag_and_release(repo, version, cmds)  # the number is right, so it tags regardless
    if not bad:
        return EXIT_OK
    file_floor_issue(version, bad, cmds)
    print("ERROR: fr_version floor mismatch at release:", file=sys.stderr)
    for b in bad:
        print(f"  - {b}", file=sys.stderr)
    return EXIT_FLOOR


# -- entry -------------------------------------------------------------------------


def dry_run(repo: Path, override: str | None, cmds: Commands) -> int:
    held = check_hold(repo, cmds)
    if held is not None:
        print(held_message(held, override))
        return EXIT_OK
    plan = compute(repo, override, cmds)
    if plan.new is None:
        tagged = "tagged" if tag_exists(repo, plan.current) else "untagged — would tag it"
        if plan.noop:
            print(f"{plan.why}\n{plan.noop}\n{plan.current} is {tagged}")
            return EXIT_OK
        print(
            f"nothing to release ({plan.why or 'no pending fragments'}); {plan.current} is {tagged}"
        )
        return EXIT_OK
    if plan.rc:
        print(
            f"would cut the RC {plan.current} -> {plan.new} ({plan.why}); "
            f"{len(plan.pending)} fragment(s) stay pending:"
        )
        for f in plan.pending:
            print(f"  - {f.path.name}: {f.bump}: {f.summary}")
        return EXIT_OK
    how = f"override {override}" if override else f"{plan.bump or 'no'} bump"
    print(
        f"would release {plan.current} -> {plan.new} ({how}) "
        f"from {len(plan.fragments)} fragment(s):"
    )
    for f in plan.fragments:
        print(f"  - {f.path.name}: {f.bump}: {f.summary}")
    return EXIT_OK


def _github_output(path: Path | None, **values: str) -> None:
    if path is not None:
        with path.open("a") as fh:
            fh.writelines(f"{k}={v}\n" for k, v in values.items())


def _run_subcommand(args: argparse.Namespace, repo: Path, cmds: Commands) -> int:
    if args.cmd == "prepare":
        out = Path(args.out)
        try:
            staged = prepare(repo, args.version or None, cmds, out)
        except ReleaseHeldError:
            _github_output(args.github_output, cut="false")
            return EXIT_OK
        if staged is None:
            _github_output(args.github_output, cut="false")
            return _finish_and_clear(repo, cmds)  # an untagged RC at HEAD is tagged here
        _github_output(
            args.github_output,
            cut="true",
            base_sha=staged.base_sha,
            staged_sha=staged.staged_sha,
            version=staged.version,
        )
        return EXIT_OK
    staged = Staged.read(Path(args.plan))
    if args.cmd == "materialise":
        materialise(repo, staged, Path(args.bundle), pin_base=args.pin_base)
        return EXIT_OK
    if args.cmd == "collect":
        check_materialised(repo, staged)
        failure = cmds.collect(repo, Path(args.out))
        if failure is not None:
            raise ReleaseError(f"collection failed:\n{failure}")
        return EXIT_OK
    if args.cmd == "test-shard":
        check_materialised(repo, staged)
        print(f"testing shard {args.group}/{args.splits} of {staged.staged_sha}")
        failure = cmds.shard(
            repo,
            staged.version,
            group=args.group,
            splits=args.splits,
            durations=Path(args.durations),
            out=Path(args.out),
        )
        if failure is not None:
            raise ReleaseError(
                f"shard {args.group}/{args.splits} is red at {staged.version}; nothing is "
                f"pushed, tagged or published:\n{failure}"
            )
        return EXIT_OK
    assert args.cmd == "publish"
    materialise(repo, staged, Path(args.bundle), pin_base=False)
    return publish(repo, staged, cmds)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--version", default=None, help="release exactly this X.Y.Z")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, write nothing")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("prepare", help="steps 1-3: stage the release commit, plan and bundle")
    p.add_argument("--out", required=True, help="directory for the plan and the bundle")
    p.add_argument("--version", default=argparse.SUPPRESS, help="release exactly this X.Y.Z")
    p.add_argument("--github-output", type=Path, default=None, help="append cut=... here")
    m = sub.add_parser("materialise", help="check out the staged commit from the bundle")
    m.add_argument("--plan", required=True)
    m.add_argument("--bundle", required=True)
    m.add_argument("--pin-base", action="store_true", help="pin origin/main to the base")
    c = sub.add_parser("collect", help="list the tests the shards must run")
    c.add_argument("--plan", required=True)
    c.add_argument("--out", required=True)
    t = sub.add_parser("test-shard", help="step 4 for one shard: probe, then the split")
    t.add_argument("--plan", required=True)
    t.add_argument("--group", type=int, required=True)
    t.add_argument("--splits", type=int, required=True)
    t.add_argument("--durations", required=True, help="the run's one durations plan")
    t.add_argument("--out", required=True, help="this shard's measured durations")
    u = sub.add_parser("publish", help="steps 5-6: push onto the base, tag, release")
    u.add_argument("--plan", required=True)
    u.add_argument("--bundle", required=True)
    return parser


def main(
    argv: list[str] | None = None, repo: Path | None = None, commands: Commands | None = None
) -> int:
    parser = _parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    # A subcommand would ignore these silently, so they are refused instead.
    if args.cmd is not None and args.dry_run:
        parser.error(f"--dry-run takes no subcommand (got {args.cmd})")
    if args.cmd not in (None, "prepare") and args.version is not None:
        parser.error(f"--version applies only to prepare (got {args.cmd})")
    repo = Path(repo or REPO)
    cmds = commands or Commands()
    try:
        if args.cmd is not None:
            return _run_subcommand(args, repo, cmds)
        if args.dry_run:
            return dry_run(repo, args.version or None, cmds)
        return release_to_main(repo, args.version or None, cmds)
    except ReleaseError as exc:
        phase = f"{args.cmd}: " if args.cmd else ""
        print(f"ERROR: {phase}{exc}", file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    raise SystemExit(main())
