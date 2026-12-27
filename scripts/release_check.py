#!/usr/bin/env python3
"""The release workflow's whole job under `queue.release: train`: check the tip of `main`, tag it.

    scripts/release_check.py mode                 # prints release=<mode> and owed_hours=<n>
    scripts/release_check.py check [--github-output FILE]
    scripts/release_check.py owed --hours N
    scripts/release_check.py queue-branch --base REF

Spec 2026-12-09-gates-and-queue R51, R53b, R53c. Under `train` the wave driver makes the
release commit (the release program, R35a, R56) and lands it as the last commit of a train
that CI tested, so the workflow runs no suite and pushes nothing to `main`. `check` reads the
tip of `main` (the checkout's HEAD, fetched with its tags and `origin/fr`) and tags and
publishes it when every one of these holds:

- the tip is a single-parent `release: vX.Y.Z[-rc.N]` commit by the release bot whose diff
  against its parent changes the version values only (`release_diff_problems`; under `repo`
  also the fragments a final consumes);
- its `fr-commit:` trailer is `none` or a commit `origin/fr` contains;
- its number follows from its recorded inputs: its `last-final:` trailer names the newest
  final tag, and the number is above it and no tag names it on another commit. Under quiet each
  merged PR's fragment is read where `fr` stood just before its merge, by the forge's push log
  (`release_forge.placed_prs`, which `fr release fragments` places with the wave driver's code:
  spec 2026-12-batch-release-fragment-pin), never by a date written in a commit;
- its notes hold only summaries of the fragments read so (an RC's preview included): a summary of
  no such fragment is refused, naming its PR when that can be told, and a fragment the notes lack
  is not;
- for a final, no gate instance that holds a final waits now (`release_forge.waiting_prs`: the
  forge read with the workflow token, fr's decision credential-free).

Once the tip is tagged (by this run or an earlier one), `check` reads the `fr_version` floors
(`floors.py`, spec 2026-09-26-version-bump-churn §3.E) added since the previous final under
`packages/*/src`. Each lower bound above that final must name the released final: for an RC, the
final it precedes. A mismatch never blocks the tag. It is reported once: one issue per version
(`<!-- fr-release-floor vX.Y.Z[-rc.N] -->`) naming each floor, and exit `EXIT_FLOOR`. A later
run over a tip whose report exists, open or closed, exits 0 and writes nothing; one whose
report is missing (an interrupted run, a failed write) files it and exits `EXIT_FLOOR`.

Tagging a tagged commit changes nothing. An untagged release commit followed by a train's new
release commit of the same number is never tagged: only the tip is. Otherwise `check` keeps one
issue (`<!-- fr-release-check -->`) current with the reason, and closes it when a later run
passes. `owed` (the daily run) keeps one issue (`<!-- fr-release-owed -->`) open while an
installable change older than *N* hours waits on `main` with no tag above it, and closes it once
none does. `queue-branch` is ci.yml's `version-sync` on an `fr-queue/**` push: a release commit
is accepted as the branch's last commit and nowhere else.

Exit 0 when the tip is tagged, nothing is due or the issue was written; 1 on a refusal; 3
(`EXIT_FLOOR`) when the tip is tagged and this run reported a floor that names another release.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import floors  # noqa: E402
import installable  # noqa: E402
import release_forge  # noqa: E402
from forge_env import credential_free_env  # noqa: E402
from release_program import (  # noqa: E402
    BOT_NAME,
    RELEASE_PREFIX,
    ReleaseError,
    release_diff_problems,
    release_subject_version,
)
from versions import FINAL_TAG_RE, RC_TAG_RE, Version  # noqa: E402

EXIT_FLOOR = 3  # tagged and released, but a floor names another release
CHECK_MARKER = "<!-- fr-release-check -->"
OWED_MARKER = "<!-- fr-release-owed -->"
CHECK_TITLE = "release check: the tip of main is a release commit that was not tagged"
OWED_TITLE = "release owed: an installable change on main has waited for its release"
CONFIG_REF = "origin/fr-config"
CONFIG_PATH = ".fr/triage.yaml"
FR_REF = "origin/fr"
_TRAILER = re.compile(r"^(fr-commit|last-final|asked): (\S+)\s*$", re.MULTILINE)
_WAITED = re.compile(r"^waited: (.+?)\s*$", re.MULTILINE)
OLDER_DRIVER = (
    "If the wave driver's fr is older than main, it read the fragments elsewhere and would do so "
    "again: install fr from main on the driver's host"
)
Merged = Callable[[str], list[dict[str, object]]]
"""The PRs merged since the last final, each placed on `fr` for the release's `fr` commit."""


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """A read, or a local tag: git never sees the workflow's token (#2109)."""
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=check,
                          env=credential_free_env())  # fmt: skip


def _out(repo: Path, *args: str) -> str:
    return _git(repo, *args).stdout


# -- mode ------------------------------------------------------------------------------


def read_mode(repo: Path) -> tuple[str, int]:
    """`queue.release` and `queue.release_owed_hours` of `.fr/triage.yaml` on `origin/fr-config`
    (`none` and 24 when the branch or file is absent). Unreadable input and the retired
    `workflow` mode refuse rather than guessing that releases are disabled."""
    import yaml

    ref = f"refs/remotes/{CONFIG_REF}"
    exists = _git(repo, "show-ref", "--exists", ref, check=False)
    if exists.returncode == 2:
        return "none", 24
    if exists.returncode != 0:
        raise ReleaseError(f"{CONFIG_REF} cannot be read: {exists.stderr.strip()}")
    shown = _git(repo, "show", f"{ref}:{CONFIG_PATH}", check=False)
    if shown.returncode != 0:
        listed = _git(repo, "ls-tree", "--name-only", ref, CONFIG_PATH, check=False)
        if listed.returncode == 0 and not listed.stdout.strip():
            return "none", 24
        raise ReleaseError(f"{CONFIG_REF}:{CONFIG_PATH} cannot be read: {shown.stderr.strip()}")
    try:
        doc = yaml.safe_load(shown.stdout)
    except yaml.YAMLError:
        raise ReleaseError(f"{CONFIG_REF}:{CONFIG_PATH} is not valid YAML") from None
    if doc is None:
        return "none", 24
    if not isinstance(doc, dict):
        raise ReleaseError(f"{CONFIG_REF}:{CONFIG_PATH} is not a mapping")
    queue = doc.get("queue")
    if queue is None:
        return "none", 24
    if not isinstance(queue, dict):
        raise ReleaseError(f"{CONFIG_REF}:{CONFIG_PATH}: `queue` is not a mapping")
    mode = queue.get("release")
    if mode is None:
        mode = "none"
    if mode == "workflow":
        raise ReleaseError(
            f"{CONFIG_REF}:{CONFIG_PATH}: `queue.release: workflow` is retired; "
            "set `queue.release: train` or `queue.release: none`"
        )
    hours = queue.get("release_owed_hours", 24)
    if mode not in ("none", "train"):
        raise ReleaseError(f"{CONFIG_REF}:{CONFIG_PATH}: `queue.release` is {mode!r}")
    if not isinstance(hours, int) or isinstance(hours, bool) or hours < 1:
        raise ReleaseError(f"{CONFIG_REF}:{CONFIG_PATH}: `queue.release_owed_hours` is {hours!r}")
    return mode, hours


# -- check -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Verdict:
    """What `check` found: *version* to tag (None: nothing), or *why* it refuses; *notes*
    names the PRs whose fragment was left out."""

    version: str | None
    why: str = ""
    tagged: bool = False
    notes: tuple[str, ...] = ()


def _tags_at(repo: Path) -> dict[str, str]:
    out = _out(repo, "for-each-ref", "--format=%(refname:short) %(*objectname) %(objectname)",
               "refs/tags")  # fmt: skip
    tags: dict[str, str] = {}
    for line in out.splitlines():
        name, *shas = line.split()
        if FINAL_TAG_RE.match(name) or RC_TAG_RE.match(name):
            tags[name] = shas[0] if shas else ""
    return tags


def judge(
    repo: Path, waiting: Callable[[], list[dict[str, object]]], merged: Merged | None = None
) -> Verdict:
    """The tip's verdict (R51); *waiting* reads what waits on a gate now (it may raise), and
    *merged* the PRs merged since the last final, placed on `fr` for the recorded fr commit
    (under quiet, for their fragments)."""
    head = _out(repo, "rev-parse", "HEAD").strip()
    message = _out(repo, "log", "-1", "--format=%B", "HEAD")
    subject = message.split("\n", 1)[0].strip()
    names = _out(repo, "log", "-1", "--format=%an%n%cn%n%P", "HEAD").split("\n")
    by_bot = [n.strip() for n in names[:2]] == [BOT_NAME, BOT_NAME]
    exact = release_subject_version(subject)
    # t8-a3: only the exact subject is a release commit; one the bot made that only starts
    # like it is a broken release, refused, and anyone else's (a PR's title) is no release
    if not subject.startswith(RELEASE_PREFIX) or (exact is None and not by_bot):
        return Verdict(None, "the tip of main is no release commit: nothing to tag")
    try:
        if exact is None:
            raise ValueError(subject)
        version = Version.parse(exact)
    except ValueError:
        return Verdict(None, f"`{subject}` names no version", tagged=False)
    tags = _tags_at(repo)
    if tags.get(version.tag) == head:
        return Verdict(version.semver, tagged=True)
    if not by_bot:
        return Verdict(None, f"{version.tag}: the tip was not made by {BOT_NAME}")
    if len(names[2].split()) != 1:
        return Verdict(None, f"{version.tag}: the tip is not a single-parent commit")
    old = _version_at(repo, "HEAD^1")
    consumed = {
        line.split("\t", 1)[1]
        for line in _out(repo, "diff", "--name-status", "--no-renames", "HEAD^1", "HEAD")
        .splitlines()
        if line.startswith("D\t.changes/") and line.endswith(".yaml") and not version.is_rc
    }  # fmt: skip
    bad = (
        ["pyproject.toml (unreadable at the parent)"] if old is None
        else release_diff_problems(repo, old, version.semver, consumed, "HEAD")
    )  # fmt: skip
    if bad:
        return Verdict(None, f"{version.tag}: the tip changes more than the version: "
                       + ", ".join(bad[:5]))  # fmt: skip
    trailers = dict(_TRAILER.findall(message))
    fr_commit = trailers.get("fr-commit")
    if fr_commit is None or "last-final" not in trailers:
        return Verdict(None, f"{version.tag}: the tip carries no `fr-commit:`/`last-final:`")
    if fr_commit != "none":
        r = _git(repo, "merge-base", "--is-ancestor", fr_commit, FR_REF, check=False)
        if r.returncode != 0:
            return Verdict(None, f"{version.tag}: its fr-commit {fr_commit[:12]} is not on "
                           f"{FR_REF}")  # fmt: skip
    finals = [Version.from_tag(t) for t in tags if FINAL_TAG_RE.match(t)]
    last = max(finals) if finals else None
    if last is None or trailers["last-final"] != last.tag:
        return Verdict(None, f"{version.tag}: it was made from the last final "
                       f"{trailers['last-final']}, but the newest final is "
                       f"{last.tag if last else 'none'}")  # fmt: skip
    if not version.final > last or (version.is_rc is False and not version > last):
        return Verdict(None, f"{version.tag} is not above the last final {last.tag}")
    if version.tag in tags:
        return Verdict(None, f"{version.tag} names another commit already")
    try:  # review p10-r3: the number the program would make from the recorded inputs
        made = expected_release(repo, version, message, tags, merged)
    except (ReleaseError, release_forge.GateStateUnknownError) as exc:
        return Verdict(None, f"{version.tag}: its recorded inputs cannot be read: {exc}")
    notes, older = made.notes, "" if fr_commit == "none" else f". {OLDER_DRIVER}"
    if made.version != version.semver:
        gives = "no release" if made.version is None else made.version
        return Verdict(None, f"{version.tag}: its recorded inputs give {gives}, not "
                       f"{version.semver}{older}", notes=notes)  # fmt: skip
    if unread := made.unknown_summaries(repo, message, fr_commit):
        n = version  # main's files say this number, so the program cannot make it again
        free = replace(n, rc=n.rc + 1) if n.rc is not None else replace(n, patch=n.patch + 1)
        return Verdict(None, f"{version.tag}: its notes hold {', '.join(unread)}, and no fragment "
                       f"its recorded inputs give says so{older}. The number {version.semver} is "
                       f"used up, and the queue may build no train until another is made: "
                       f"`fr triage queue release --version {free.semver}`",
                       notes=notes)  # fmt: skip
    if not version.is_rc:
        try:
            holding = sorted({f"#{w.get('number')} {g}" for w in waiting()
                              for g in (w.get("final") or [])})  # type: ignore[union-attr]  # fmt: skip
        except (release_forge.GateStateUnknownError, ReleaseError) as exc:
            return Verdict(None, f"{version.tag}: what waits on a gate is unknown: {exc}")
        if holding:
            return Verdict(None, f"{version.tag}: {', '.join(holding)} still wait", notes=notes)
    return Verdict(version.semver, notes=notes)


def _input_commit(repo: Path, subject: str) -> str:
    """The first commit of the run of release commits named *subject* that ends at HEAD: an
    untagged release followed by a train's new one of the same number (which changes no file)
    was made from the same inputs as the first."""
    first = "HEAD"
    while True:
        parent = _git(repo, "rev-parse", "--verify", "-q", f"{first}^1", check=False).stdout.strip()
        if not parent:
            return first
        said = _out(repo, "log", "-1", "--format=%s", parent).strip()
        if said != subject:
            return _out(repo, "rev-parse", first).strip()
        first = parent


def _waiting_of(message: str) -> list[dict[str, object]] | None:
    """The `waited:` trailer as the program's `waiting` facts (None: unknown)."""
    found = _WAITED.search(message)
    said = found.group(1) if found else "unknown"
    if said == "unknown":
        return None
    if said == "none":
        return []
    out: list[dict[str, object]] = []
    for item in said.split(", "):
        number, _, gate = item.partition(" ")
        if not number.startswith("#") or not gate:
            raise ReleaseError(f"the waited: trailer names {item!r}")
        out.append({"number": int(number[1:]), "final": [gate]})
    return out


@dataclass(frozen=True)
class Expected:
    """The release the recorded inputs give: its *version* (None: none), the *notes* on the PRs
    left out, the *summaries* of its fragments as a release shows them, and the *prs*."""

    version: str | None
    notes: tuple[str, ...]
    summaries: frozenset[str]
    prs: list[dict[str, object]]

    def unknown_summaries(self, repo: Path, message: str, fr_commit: str) -> list[str]:
        """Each summary in the release commit's *message* that is none of `summaries`, with the
        PR whose fragment says it at the release's own *fr_commit*, where a driver one release
        behind reads every fragment; without one when no PR's does."""
        import changes

        said = [line[2:] for line in message.split("\n") if line.startswith("- ")]
        unknown = [line for line in dict.fromkeys(said) if line not in self.summaries]
        if not unknown:
            return []
        whose: dict[str, object] = {}
        for pr in self.prs:
            bare = {k: v for k, v in pr.items() if k not in ("frCommit", "frPrevious")}
            try:
                read = changes.load_released(repo, [bare], fr_commit).fragments
            except changes.FragmentError, changes.GitReadError:
                continue  # it names the PR only: the refusal stands without it
            whose |= {changes.rendered(f): pr.get("number") for f in read}
        return [f"{x} (PR #{whose[x]})" if x in whose else x for x in unknown]


def expected_release(
    repo: Path, version: Version, message: str, tags: dict[str, str], merged: Merged | None
) -> Expected:
    """Review p10-r3: the release `release_program.decide` makes from the inputs the tip
    records (the tags its input commit saw, the fragments where `fr` stood at each merge but
    no later than its `fr-commit:`, or in its input tree, the `waited:` verdict, an `asked:`
    number), by the program's own code, with the PRs whose fragment was left out."""
    import tempfile

    import changes
    import release_program as rp

    trailers = dict(_TRAILER.findall(message))
    start = _input_commit(repo, message.split("\n", 1)[0].strip())
    parent = f"{start}^1"
    seen = dict(tags)  # every tag, as the program was handed them; the tip's own is not one
    fr_commit = trailers["fr-commit"]
    notes: tuple[str, ...] = ()
    prs: list[dict[str, object]] = []
    if fr_commit != "none":
        if merged is None:
            raise ReleaseError("the merged PRs are needed to read the fragments on fr")
        try:
            prs = merged(fr_commit)
            released = changes.load_released(repo, prs, fr_commit)
        except (changes.FragmentError, changes.GitReadError) as exc:
            raise ReleaseError(str(exc)) from None
        pending = released.fragments
        notes = tuple(f"left out: {s}" for s in released.stale)
    else:
        with tempfile.TemporaryDirectory(prefix="fr-release-check-") as tmp:
            listed = _out(repo, "ls-tree", "--name-only", parent, f"{changes.CHANGES_DIR}/")
            for path in listed.split():
                if path.endswith(".yaml"):
                    target = Path(tmp) / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(_out(repo, "show", f"{parent}:{path}"))
            pending = changes.load_pending(Path(tmp))

    def contained(tag: str) -> bool:
        return _git(repo, "merge-base", "--is-ancestor", seen[tag], parent,
                    check=False).returncode == 0  # fmt: skip

    def installable_since(tag: str) -> bool:
        names = _out(repo, "diff", "--name-only", "--no-renames", seen[tag], parent).splitlines()
        return any(installable.is_installable(n) for n in names)

    decision = rp.decide(tags=seen, contained=contained, pending=pending,
                         waiting=_waiting_of(message), installable_since=installable_since,
                         asked=trailers.get("asked"))  # fmt: skip
    if decision.last_final != trailers.get("last-final"):
        raise ReleaseError(f"the inputs give the last final {decision.last_final}, the tip "
                           f"records {trailers.get('last-final')}")  # fmt: skip
    return Expected(decision.version if decision.kind != "none" else None, notes,
                    frozenset(changes.rendered(f) for f in pending), prs)  # fmt: skip


def _version_at(repo: Path, ref: str) -> str | None:
    import tomllib

    shown = _git(repo, "show", f"{ref}:pyproject.toml", check=False).stdout
    found = tomllib.loads(shown).get("project", {}).get("version") if shown else None
    return found if isinstance(found, str) else None


# -- the issue ------------------------------------------------------------------------


def _find_issue(cmds: release_forge.Commands, marker: str, state: str = "open") -> int | None:
    r = cmds.gh(["issue", "list", "--state", state, "--search", f'"{marker}" in:body',
                 "--json", "number,body", "--limit", "20"])  # fmt: skip
    if r.returncode != 0:
        raise ReleaseError(f"cannot read the issue: {(r.stderr or r.stdout).strip()}")
    import json

    for issue in json.loads(r.stdout or "[]"):
        if marker in str(issue.get("body", "")):
            return int(issue["number"])
    return None


def keep_issue(cmds: release_forge.Commands, marker: str, title: str, body: str | None) -> None:
    """One issue per *marker*: written with *body*, or closed when *body* is None."""
    number = _find_issue(cmds, marker)
    if body is None:
        if number is not None:
            cmds.gh(["issue", "close", str(number), "--comment", "Passed on a later run."])
        return
    text = f"{marker}\n{body}"
    if number is None:
        r = cmds.gh(["issue", "create", "--title", title, "--body", text])
    else:
        r = cmds.gh(["issue", "edit", str(number), "--body", text])
    if r.returncode != 0:
        raise ReleaseError(f"cannot write the issue: {(r.stderr or r.stdout).strip()}")


def check(repo: Path, cmds: release_forge.Commands) -> int:
    """R51, R53b: tag and publish the tip, or say why in the one issue."""

    @cache
    def facts() -> tuple[Version | None, str | None, list[dict[str, object]]]:
        return release_forge.merged_facts(repo, cmds)

    def merged(fr_commit: str) -> list[dict[str, object]]:
        return release_forge.placed_prs(repo, cmds, facts()[2], fr_commit)

    verdict = judge(repo, lambda: release_forge.waiting_prs(repo, cmds, facts()), merged)
    for note in verdict.notes:  # R3: a fragment left out is named
        print(note)
    if verdict.version is None and verdict.why.startswith("the tip of main is no release"):
        print(verdict.why)
        keep_issue(cmds, CHECK_MARKER, CHECK_TITLE, None)
        return 0
    if verdict.version is None:
        head = _out(repo, "rev-parse", "HEAD").strip()
        print(f"not tagged: {verdict.why}", file=sys.stderr)
        left_out = "".join(f"- {note}\n" for note in verdict.notes)  # R3
        body = (
            f"The release check refused the tip of main, `{head}`:\n\n{verdict.why}\n\n"
            + (f"{left_out}\n" if left_out else "")
            + "Nothing was tagged. Unless the reason above names a command to run, the wave driver "
            "makes the next release commit on its next pass; "
            "`fr triage queue release --version <X>` asks for one."
        )
        keep_issue(cmds, CHECK_MARKER, CHECK_TITLE, body)
        return 1
    if verdict.tagged:
        print(f"v{verdict.version} is tagged already; nothing to do")
        if not release_forge.release_exists(Version.parse(verdict.version).tag, cmds):
            release_forge.create_release(repo, verdict.version, cmds)
    else:
        release_forge.tag_and_release(repo, verdict.version, cmds)
    keep_issue(cmds, CHECK_MARKER, CHECK_TITLE, None)
    return check_floors(repo, verdict.version, cmds)


# -- the tag-time floor check (spec 2026-09-26-version-bump-churn §3.E) ---------------------


def floor_mismatches(repo: Path, version: str) -> list[str]:
    """Every floor added since the previous final whose lower bound is above that final and
    is not *version*, a final (at an RC, the final it precedes), as `path:line: ...`. The
    previous final is the newest final the tip's parent holds, so the tip's own tag is never
    it and a rerun judges the same floors."""
    held = _out(repo, "tag", "--merged", "HEAD^1", "--list", "v*").split()
    finals = [Version.from_tag(t) for t in held if FINAL_TAG_RE.match(t)]
    if not finals:
        return []
    prev = max(finals)
    changed = _out(repo, "diff", "--name-only", "--no-renames", prev.tag, "HEAD").splitlines()
    bad: list[str] = []
    for path in changed:
        if not floors.is_floor_path(path):
            continue
        now = _git(repo, "show", f"HEAD:{path}", check=False)
        if now.returncode != 0:  # deleted since the previous final
            continue
        before = _git(repo, "show", f"{prev.tag}:{path}", check=False)
        old = before.stdout if before.returncode == 0 else None
        for floor in floors.new_floors(old, now.stdout):
            if not floors.lower_bound_ok(floor.lower, prev.semver, version):
                bad.append(f"{path}:{floor.line}: >={floor.lower} should be >={version}")
    return bad


def check_floors(repo: Path, version: str, cmds: release_forge.Commands) -> int:
    """After the tag: report a floor mismatch once, in one issue per release, and exit
    EXIT_FLOOR. A release whose report exists, open or closed, is reported: exit 0 and write
    nothing, so the daily run never fails again over it. A missing report (an interrupted run,
    a failed write) is filed by the next run."""
    released = Version.parse(version)
    final = released.final.semver
    bad = floor_mismatches(repo, final)
    if not bad:
        return 0
    marker = f"<!-- fr-release-floor {released.tag} -->"
    if _find_issue(cmds, marker, state="all") is not None:
        print(f"{released.tag}: its fr_version floor mismatch is reported already")
        return 0
    r = cmds.gh(["issue", "create", "--title",
                 f"release {released.tag}: an fr_version floor names a different release",
                 "--body", f"{marker}\n`release_check.py` tagged {released.tag}, but these "
                 "floors, added since the previous final, name an unreleased version other "
                 "than the one that shipped them:\n\n" + "\n".join(f"- `{b}`" for b in bad)
                 + f"\n\nFix: a patch PR setting each lower bound to `>={final}` "
                 "(spec 2026-09-26-version-bump-churn §3.E)."])  # fmt: skip
    if r.returncode != 0:
        raise ReleaseError(f"cannot write the issue: {(r.stderr or r.stdout).strip()}")
    print(f"ERROR: fr_version floor mismatch at {released.tag}:", file=sys.stderr)
    for b in bad:
        print(f"  - {b}", file=sys.stderr)
    return EXIT_FLOOR


def owed(repo: Path, cmds: release_forge.Commands, hours: int, now: datetime | None = None) -> int:
    """R53c: one issue while an installable change has waited longer than *hours* for a tag."""
    tags = _out(repo, "tag", "--merged", "HEAD", "--sort=-creatordate").split()
    newest = next((t for t in tags if FINAL_TAG_RE.match(t) or RC_TAG_RE.match(t)), None)
    span = f"{newest}..HEAD" if newest else "HEAD"
    since = None
    # review p10-r5: landing times on main, so first parent only
    for line in _out(repo, "log", "--reverse", "--first-parent", "--format=%H %cI",
                     span).splitlines():  # fmt: skip
        sha, when = line.split()
        if _installable(repo, sha):
            since = datetime.fromisoformat(when)
            break
    now = now or datetime.now(UTC)
    if since is not None and now - since > timedelta(hours=hours):
        keep_issue(cmds, OWED_MARKER, OWED_TITLE,
                   f"An installable change has waited on main since {since.isoformat()}, more "
                   f"than {hours} hours, with no release tag above {newest or 'none'}. The "
                   "wave driver makes the release on its next pass when no PR is ready and no "
                   "release is blocked: is it running, and is a release blocked "
                   "(`fr triage queue release --retry`)?")  # fmt: skip
        print(f"release owed since {since.isoformat()}")
        return 0
    keep_issue(cmds, OWED_MARKER, OWED_TITLE, None)
    print("no release owed longer than the limit")
    return 0


def _installable(repo: Path, sha: str) -> bool:
    """Whether *sha* changed an installable path against its first parent."""
    names = _out(repo, "diff", "--name-only", "--no-renames", f"{sha}^1", sha).splitlines()
    return any(installable.is_installable(n) for n in names)


# -- the queue branch (ci.yml version-sync) ---------------------------------------------


def queue_branch(repo: Path, base: str) -> int:
    """R51: on an `fr-queue/**` push only the last commit may be a release commit."""
    shas = _out(repo, "rev-list", "--reverse", "--first-parent", f"{base}..HEAD").split()
    for i, sha in enumerate(shas):
        subject = _out(repo, "log", "-1", "--format=%s", sha).strip()
        if release_subject_version(subject) is not None and i != len(shas) - 1:  # t8-a3
            print(f"refused: {sha[:12]} `{subject}` is a release commit that is not the "
                  "branch's last commit", file=sys.stderr)  # fmt: skip
            return 1
    print("ok: a release commit, if any, is the branch's last commit")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    mode = sub.add_parser("mode")
    mode.add_argument("--github-output", type=Path)
    sub.add_parser("check")
    o = sub.add_parser("owed")
    o.add_argument("--hours", type=int, required=True)
    q = sub.add_parser("queue-branch")
    q.add_argument("--base", required=True)
    args = parser.parse_args(argv)
    repo = Path.cwd()
    try:
        if args.cmd == "mode":
            got, hours = read_mode(repo)
            text = f"release={got}\nowed_hours={hours}\n"
            print(text, end="")
            if args.github_output:
                with args.github_output.open("a") as fh:
                    fh.write(text)
            return 0
        if args.cmd == "queue-branch":
            return queue_branch(repo, args.base)
        cmds = release_forge.Commands()
        if args.cmd == "check":
            return check(repo, cmds)
        return owed(repo, cmds, args.hours)
    except ReleaseError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
