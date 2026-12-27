#!/usr/bin/env python3
"""The release program: a tree and facts in, a release commit or none out.

    scripts/release_program.py --tree DIR --facts FILE

Spec 2026-12-09-gates-and-queue R56, R35a. Under `queue.release: train` the wave driver runs
this program (named in `.fr/triage.yaml` as `queue.release_program`) once per slot of a train,
from the copy at the tip of `main` (a slot's copy is not reviewed), on its own host, with no
forge credential and no network in its environment. It reads nothing from the forge: fr reads
the forge and hands the program the facts.

*DIR* is a throwaway git repository the driver made for this run, sharing nothing with its
clone, with the slot's combination (the tip of `main` plus the PRs up to the slot) checked out
and the tags and the `fr` commit as refs. The program commits there; the driver takes the
files it left and makes the release commit itself, with the `message` the answer names.
*FILE* is a JSON document (`FACTS_SCHEMA`):

    schema        1
    tags          {tag name: the commit it names}: the number is computed from these, never
                  from the version files
    waiting       [{number, gates, final}] or null: what still waits on a post-merge gate, for
                  the PRs merged since the last final plus the PRs of the slot, as
                  `fr.release_status` judges it (`final`: the instances that hold a final,
                  R36b); null when the gate state cannot be read
    environments  the repo's environments as fr read them (recorded only)
    fr_sha        under quiet, the release's `fr` commit, recorded as its `fr-commit:` (R55);
                  null under `repo`, where the fragments are the tree's own `.changes/*.yaml`
    prs           the PRs whose fragments count (merged since the last final, plus the slot's,
                  each as merged at the slot's build): number, headRefName, mergedAt,
                  isCrossRepository, headRepositoryOwner, and where the driver's push log says
                  `fr` stood (`fr.release_fragments.place`, spec
                  2026-12-batch-release-fragment-pin): frCommit, the commit the fragment is
                  read at (null: `fr` did not exist), and frPrevious, where `fr` stood at the
                  previous merge from the same head (absent: there was none), whose text the
                  fragment must not still have to count; frPreviousCut: true when the log does
                  not reach that merge, and frPrevious is the oldest commit it knows. A driver
                  one release behind sends none of them: each fragment is then read at fr_sha
                  with no freshness test, and a note says so
    slot          the numbers of the PRs of the slot, front first (empty: a release made alone);
                  absent from a driver one release behind
    version       optional: the number the operator asked for (`fr triage queue release
                  --version`, R52). It is made, or the program refuses: it must be above the
                  last final and no existing tag, and a final still needs no holding gate to
                  wait (a candidate number gives a candidate)

The rule (R35a): when no gate instance that holds a final waits, a final, if a fragment is
pending or the newest tag the tree contains is a release candidate; when one waits or the gate
state cannot be read, a release candidate, if anything installable changed since the newest
tag the tree contains (`installable.py`); otherwise no release. With no pending fragment and a
final as the newest tag there is nothing to release, a candidate included.

It prints ONE JSON answer (`ANSWER_SCHEMA`) on stdout: `{"schema", "release": "final" | "rc" |
"none", "version", "commit", "message", "why", "notes", "last_final", "waited",
"github_actions_bot"}`. `notes` is a list of lines for the operator, whatever the release: each PR
left out because its fragment is an earlier PR's, and a driver too old for this program.
The boolean asks the queue to use the same fixed bot metadata when it recreates the commit.
When a release is due the program leaves
ONE commit in *DIR* on its HEAD that changes the version values only (and, under `repo`, removes
the fragments a final consumes), with the trailers `fr-commit: <sha | none>`, `landed: <#12 #13
| none>`, `last-final: <tag | none>` and `waited: <instances | none | unknown>`. `landed` names
the `slot` PRs, whose fragments this release read at its `fr-commit:`; it is left out when the
facts name no slot. `fr.release_fragments` reads both back. A refusal (exit 1) prints
`{"schema", "error"}` and leaves the tree as it was; a usage error exits 2.

`release_check.py` uses the same decision and diff checks before tagging the train.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import changes  # noqa: E402
import installable  # noqa: E402
import version_surfaces as vs  # noqa: E402
from forge_env import credential_free_env  # noqa: E402
from versions import FINAL_TAG_RE, RC_TAG_RE, Version  # noqa: E402

FACTS_SCHEMA = 1
ANSWER_SCHEMA = 1

BOT_NAME = "github-actions[bot]"
BOT_EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"
RELEASE_PREFIX = "release: v"
RELEASE_SUBJECT = re.compile(r"release: v(\d+\.\d+\.\d+(?:-rc\.\d+)?)")
"""The whole subject of a release commit; one only titled `release: v...` is none (t8-a3)."""


def release_subject_version(subject: str) -> str | None:
    """The version a release commit's *subject* names, None when it is no release subject."""
    m = RELEASE_SUBJECT.fullmatch(subject.strip())
    return m.group(1) if m else None


GROUP_TITLES = {"major": "Major changes", "minor": "Minor changes", "patch": "Patch changes"}

EXIT_REFUSED = 1  # a refusal: invalid input, stale lock, stray diff, protection

ARTIFACT_ROOT = "docs/fr"
"""A copy of `fr.artifacts.paths.ARTIFACT_ROOT`: the release's `prepare` job and the wave
driver run this script with no project installed. tests/unit/test_tripwire_artifact_root.py
pins the two equal."""

ARTIFACT_TREES = (
    f"{ARTIFACT_ROOT}/",
    "docs/superpowers/",  # fr-paths-fallback: the old root
    "docs/acceptance/",
)
"""The trees fr's artifacts live in, on this repo's product branch or, under quiet, on `fr`
(`fr.artifacts.paths.OWNED_TREES`, the old root included). A release migrates and commits
none of them (spec 2026-12-09-quiet-cutover R27): a PR that moves an artifact's version
migrates its own artifacts, and a read across features migrates in memory."""


class ReleaseError(Exception):
    """A refusal: nothing is released, and the message says why."""

    def __init__(self, message: str, code: int = EXIT_REFUSED) -> None:
        super().__init__(message)
        self.code = code


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    r = subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, env=credential_free_env()
    )
    if check and r.returncode != 0:
        raise ReleaseError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r


def _out(repo: Path, *args: str) -> str:
    return _git(repo, *args).stdout


# -- the release commit, shared with release_forge.py ---------------------------


def commit_body(fragments: list[changes.Fragment]) -> str:
    """Every summary, grouped by bump (major first)."""
    groups: list[str] = []
    for bump in reversed(changes.BUMPS):
        summaries = [changes.rendered(f) for f in fragments if f.bump == bump]
        if summaries:
            groups.append("\n".join([f"{GROUP_TITLES[bump]}:", *(f"- {s}" for s in summaries)]))
    return "\n\n".join(groups)


def verify_staged(repo: Path, old: str, new: str, fragments: list[changes.Fragment]) -> None:
    """The staged diff is only version values moving `old` -> `new` and removed fragments."""
    consumed = {f.path.relative_to(repo).as_posix() for f in fragments}
    bad = release_diff_problems(repo, old, new, consumed)
    if bad:
        raise ReleaseError(
            "the release commit may carry only version values and consumed fragments "
            "(no CI runs on it, and a release migrates no artifact); refusing — staged "
            "outside that set:\n" + "\n".join(f"  - {b}" for b in bad)
        )


def release_diff_problems(
    repo: Path, old: str, new: str, consumed: set[str], commit: str | None = None
) -> list[str]:
    """Every path of a release's diff outside what a release commit itself writes (version
    values `old` -> `new`, *consumed* fragments removed): the staged diff, or *commit* against
    its first parent. A path below an artifact tree is named as one."""
    per_file: dict[str, int] = {}
    for s in vs.version_surfaces(repo):
        per_file[s.file] = per_file.get(s.file, 0) + 1
    span = ["--cached"] if commit is None else [f"{commit}^1", commit]
    bad: list[str] = []
    for line in _out(repo, "diff", *span, "--name-status", "--no-renames").splitlines():
        status, path = line.split("\t", 1)
        if path in consumed and status == "D":
            continue
        # `split("\n")`, never `splitlines()`: that also breaks on \x85, U+2028 and
        # friends, leaving the rest of a changed line unprefixed and so unchecked.
        diff = [d.rstrip("\r") for d in _out(repo, "diff", *span, "-U0", "--", path).split("\n")]
        removed = [d[1:] for d in diff if d.startswith("-") and not d.startswith("---")]
        added = [d[1:] for d in diff if d.startswith("+") and not d.startswith("+++")]
        if path not in per_file and path.startswith(ARTIFACT_TREES):
            bad.append(f"{path} ({status})")
            continue
        if path not in per_file or status != "M":
            bad.append(f"{path} ({status})")
            continue
        # Each surface in its own spelling: PEP 440 `X.Y.ZrcN` on a Python one (R25).
        was, now = vs.spelling(path, old), vs.spelling(path, new)
        if (
            len(added) != per_file[path]
            or [r.replace(was, now) for r in removed] != added
            or any(was not in r for r in removed)
        ):
            bad.append(f"{path} (a line other than its version value)")
    return bad


# -- the rule (R35a) ----------------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    """What the train's slot releases: `final`, `rc` or `none`, at *version* (semver)."""

    kind: str
    version: str | None
    why: str
    last_final: str | None
    fragments: list[changes.Fragment] = field(default_factory=list)  # a final consumes them


def _tag_versions(names: Sequence[str]) -> list[tuple[Version, str]]:
    return sorted(
        (Version.from_tag(t), t) for t in names if FINAL_TAG_RE.match(t) or RC_TAG_RE.match(t)
    )


def decide(
    *,
    tags: Mapping[str, str],
    contained: Callable[[str], bool],
    pending: list[changes.Fragment],
    waiting: list[Mapping[str, object]] | None,
    installable_since: Callable[[str], bool],
    asked: str | None = None,
) -> Decision:
    """R35a's rule over the tags (`tags`, every one; `contained(tag)`: whether the tree's HEAD
    contains it), the pending fragments, what waits (None: unknown) and whether anything
    installable changed since a tag. The number comes from the tags alone."""
    every = _tag_versions(list(tags))
    finals = [v for v, _ in every if not v.is_rc]
    last = max(finals) if finals else None
    if last is None:
        raise ReleaseError("no final tag vX.Y.Z exists to number a release from")
    on_line = [(v, t) for v, t in every if contained(t)]
    newest = on_line[-1] if on_line else None
    taken = {v for v, _ in every}
    bump = changes.aggregate(pending)
    holding = sorted(_waited(waiting))
    waits = waiting is None or bool(holding)
    if asked is not None:
        return _asked(asked, last, taken, waits, waiting, holding, pending)
    if bump is not None:
        target = last.bumped(bump)
        while target in taken:  # a manual tag: bump past it, never re-tag
            target = target.bumped(bump)
    elif newest is not None and newest[0].is_rc:
        target = newest[0].final
    else:
        return Decision("none", None, "no pending fragment, and the newest tag is a final",
                        last.tag)  # fmt: skip
    if not waits:
        if target in taken:
            return Decision("none", None, f"{target.tag} exists already", last.tag)
        return Decision("final", target.semver, "no gate instance that holds a final waits",
                        last.tag, pending)  # fmt: skip
    reason = (
        "the gate state cannot be read" if waiting is None
        else f"{', '.join(holding)} still wait{'s' if len(holding) == 1 else ''}"
    )  # fmt: skip
    since = newest[1] if newest is not None else last.tag
    if not installable_since(since):
        return Decision(
            "none", None, f"{reason}, and nothing installable changed since {since}", last.tag
        )
    n = 1 + max((v.rc or 0 for v, _ in every if v.is_rc and v.final == target), default=0)
    return Decision("rc", target.with_rc(n).semver, reason, last.tag)


def _asked(
    asked: str,
    last: Version,
    taken: set[Version],
    waits: bool,
    waiting: list[Mapping[str, object]] | None,
    holding: list[str],
    pending: list[changes.Fragment],
) -> Decision:
    """R52: the number the operator asked for, or a refusal that says why it cannot be made."""
    try:
        target = Version.parse(asked)
    except ValueError:
        raise ReleaseError(f"the asked {asked!r} is not a version X.Y.Z or X.Y.Z-rc.N") from None
    if target in taken:
        raise ReleaseError(f"the asked {target.tag} exists already")
    if not target.final > last:
        raise ReleaseError(f"the asked {target.semver} is not above the last final {last.tag}")
    if target.is_rc:
        return Decision("rc", target.semver, f"{target.semver} was asked for", last.tag)
    if waits:
        why = ("the gate state cannot be read" if waiting is None
               else f"{', '.join(holding)} still wait")  # fmt: skip
        raise ReleaseError(f"the asked final {target.semver} cannot be made: {why}")
    return Decision("final", target.semver, f"{target.semver} was asked for", last.tag, pending)


def _waited(waiting: list[Mapping[str, object]] | None) -> set[str]:
    """`#<n> <instance>` for every waiting instance that holds a final."""
    out: set[str] = set()
    for w in waiting or []:
        final = w.get("final")
        if not isinstance(final, list):
            raise ReleaseError(f"a waiting PR's `final` is not a list: {w!r}")
        out.update(f"#{w.get('number')} {g}" for g in final)
    return out


# -- the facts ------------------------------------------------------------------------


@dataclass(frozen=True)
class Facts:
    tags: dict[str, str]
    waiting: list[Mapping[str, object]] | None
    fr_sha: str | None
    prs: list[dict[str, object]]
    version: str | None = None
    slot: list[int] | None = None


def read_facts(path: Path) -> Facts:
    """The facts at *path*; a document of another schema or shape refuses."""
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise ReleaseError(f"cannot read the facts in {path}: {exc}") from None
    if not isinstance(raw, dict) or raw.get("schema") != FACTS_SCHEMA:
        raise ReleaseError(f"{path}: the facts are not schema {FACTS_SCHEMA}")
    tags, waiting = raw.get("tags"), raw.get("waiting")
    prs, fr_sha = raw.get("prs", []), raw.get("fr_sha")
    if not isinstance(tags, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in tags.items()
    ):
        raise ReleaseError(f"{path}: `tags` is not a map of tag name to commit")
    if waiting is not None and (
        not isinstance(waiting, list) or not all(isinstance(w, dict) for w in waiting)
    ):
        raise ReleaseError(f"{path}: `waiting` is neither a list of PRs nor null")
    if not isinstance(prs, list) or not all(isinstance(p, dict) for p in prs):
        raise ReleaseError(f"{path}: `prs` is not a list of PRs")
    if fr_sha is not None and not isinstance(fr_sha, str):
        raise ReleaseError(f"{path}: `fr_sha` is neither a commit nor null")
    version = raw.get("version")
    if version is not None and not isinstance(version, str):
        raise ReleaseError(f"{path}: `version` is neither a version nor absent")
    slot = raw.get("slot")
    if slot is not None and (not isinstance(slot, list) or any(type(n) is not int for n in slot)):
        raise ReleaseError(f"{path}: `slot` is neither a list of PR numbers nor absent")
    return Facts(dict(tags), waiting, fr_sha, prs, version, slot)


UPGRADE = (
    "the driver's fr is older than this program and placed no merge on fr, so each fragment "
    "was read at the release's fr commit with no freshness test; install fr from main on the "
    "driver's host"
)


def pending_fragments(tree: Path, facts: Facts) -> tuple[list[changes.Fragment], list[str]]:
    """The fragments a release would consume, and the answer's `notes` on them: under quiet
    those of `prs` read on `fr` where each record places it (`changes.load_released`, both
    layouts), the PRs left out because their fragment is the earlier PR's from that head
    named, and `UPGRADE` for facts that place no merge; under `repo` the tree's `.changes/`."""
    if facts.fr_sha is None:
        try:
            return changes.load_pending(tree), []
        except changes.FragmentError as exc:
            raise ReleaseError(f"invalid fragment, refusing to release over it — {exc}") from None
    try:
        released = changes.load_released(tree, facts.prs, facts.fr_sha)
    except changes.FragmentError as exc:
        raise ReleaseError(f"invalid fragment, refusing to release over it — {exc}") from None
    except changes.GitReadError as exc:
        raise ReleaseError(f"the change fragments on fr could not be read: {exc}") from None
    notes = [f"left out: {one}" for one in released.stale]
    if any("frCommit" not in pr for pr in facts.prs):
        notes.append(UPGRADE)
    return released.fragments, notes


def _contained(tree: Path, tags: Mapping[str, str]) -> Callable[[str], bool]:
    def contained(tag: str) -> bool:
        r = _git(tree, "merge-base", "--is-ancestor", tags[tag], "HEAD", check=False)
        if r.returncode in (0, 1):
            return r.returncode == 0
        raise ReleaseError(f"cannot tell whether HEAD contains {tag}: {r.stderr.strip()}")

    return contained


def _installable_since(tree: Path, tags: Mapping[str, str]) -> Callable[[str], bool]:
    def changed(tag: str) -> bool:
        try:
            return installable.installable_changed(
                tree, tag, env=credential_free_env(), ref=tags[tag]
            )
        except (subprocess.CalledProcessError, OSError) as exc:
            detail = getattr(exc, "stderr", None) or str(exc)
            if isinstance(detail, bytes):
                detail = detail.decode(errors="replace")
            raise ReleaseError(
                f"cannot tell what changed since {tag}, and that is not the same as nothing: "
                f"{str(detail).strip()}"
            ) from None

    return changed


# -- the commit -------------------------------------------------------------------------


def _waited_trailer(waiting: list[Mapping[str, object]] | None) -> str:
    if waiting is None:
        return "unknown"
    return ", ".join(sorted(_waited(waiting))) or "none"


def make_commit(
    tree: Path, decision: Decision, facts: Facts, pending: list[changes.Fragment]
) -> tuple[str, str]:
    """The release commit of *decision* on *tree*'s HEAD: its sha and its message."""
    assert decision.version is not None
    if _out(tree, "status", "--porcelain", "--untracked-files=no").strip():
        raise ReleaseError(
            "the tree has uncommitted changes: refusing to commit a release over them"
        )
    old = next(s.value for s in vs.version_surfaces(tree) if s.file == vs.ROOT_PYPROJECT)
    vs.write_version(tree, decision.version)
    consumed = decision.fragments if facts.fr_sha is None else []
    for f in consumed:  # under quiet nothing is deleted: the fragments are on `fr`
        _git(tree, "rm", "--quiet", "--", f.path.relative_to(tree).as_posix())
    _git(tree, "add", "--update")
    try:
        verify_staged(tree, old, decision.version, consumed)
    except ReleaseError:
        _git(tree, "reset", "--quiet", "--hard", "HEAD")
        raise
    body = commit_body(decision.fragments)
    if decision.kind == "rc":  # an RC consumes nothing; its notes name what it previews
        lead = f"Release candidate: {decision.why}."
        previews = commit_body(pending)
        body = f"{lead}\n\n{previews}" if previews else lead
    trailers = "\n".join([
        f"fr-commit: {facts.fr_sha or 'none'}",
        *([] if facts.slot is None
          else [f"landed: {' '.join(f'#{n}' for n in facts.slot) or 'none'}"]),
        f"last-final: {decision.last_final or 'none'}",
        f"waited: {_waited_trailer(facts.waiting)}",
        *([f"asked: {facts.version}"] if facts.version else []),  # p10-r3: the check reads it
    ])  # fmt: skip
    message = f"{RELEASE_PREFIX}{decision.version}\n\n" + (f"{body}\n\n" if body else "") + trailers
    _git(
        tree, "-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_EMAIL}",
        "-c", "commit.gpgsign=false", "commit", "--quiet", "--no-verify",
        "--allow-empty",  # the files say the number of an untagged release already
        "--cleanup=verbatim", "-m", message,
    )  # fmt: skip
    return _out(tree, "rev-parse", "HEAD").strip(), message


def run(tree: Path, facts_path: Path) -> dict[str, object]:
    """The answer for *tree* and the facts at *facts_path*; raises `ReleaseError`."""
    facts = read_facts(facts_path)
    pending, notes = pending_fragments(tree, facts)
    decision = decide(
        tags=facts.tags,
        contained=_contained(tree, facts.tags),
        pending=pending,
        waiting=facts.waiting,
        installable_since=_installable_since(tree, facts.tags),
        asked=facts.version,
    )
    commit = message = None
    if decision.kind != "none":
        commit, message = make_commit(tree, decision, facts, pending)
    return {
        "schema": ANSWER_SCHEMA,
        "release": decision.kind,
        "version": decision.version,
        "commit": commit,
        "message": message,
        "github_actions_bot": commit is not None,
        "why": decision.why,
        "notes": notes,
        "last_final": decision.last_final,
        "waited": _waited_trailer(facts.waiting),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tree", required=True, type=Path)
    parser.add_argument("--facts", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        answer = run(args.tree.resolve(), args.facts)
    except ReleaseError as exc:
        print(json.dumps({"schema": ANSWER_SCHEMA, "error": str(exc)}))
        return exc.code
    print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
