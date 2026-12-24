#!/usr/bin/env python3
"""The `change-fragment` PR gate (spec 2026-09-26-version-bump-churn §3.B, §3.E).

    uv run --no-project python scripts/check-change-fragment.py <base-ref>

Three rules over the diff `<base>...HEAD` (so against the merge base, never
the base tip — a release on main after the branch point is not this PR's
version edit):

1. **Bump-required paths need a fragment.** If a changed path `requires_bump`,
   the diff must ADD a valid `.changes/<slug>.yaml`. Modifying or deleting an
   existing fragment does not count; any fragment the diff touches must parse.
2. **PRs never change a version value.** Every `version_surfaces()` value is
   read at the merge base and at HEAD; a changed value fails, naming the file.
   A surface the PR adds (a new member's `pyproject.toml`, its `uv.lock` entry,
   a new plugin manifest) passes only when it equals the base version.
3. **Floors name the predicted release.** A `fr_version` floor the diff adds
   under `packages/*/src` whose lower bound is newer than the base version must
   equal `base + the highest bump of the added fragments`.

Under a quiet repo (spec 2026-12-09-quiet-cutover R54; the switch on `origin/fr-config`) the
fragment is not in the diff: it is the `change-fragment` artifact in the PR head's feature root
on `origin/fr`, named by `GITHUB_HEAD_REF` (a fork's as `<owner>:<branch>`, from the Actions
event). It counts only when it changed after the previous merge from the same head (`gh`, with
`GH_TOKEN`). Rule 1 then asks that file, and rule 3 predicts from it. A quiet repo whose
`origin/fr` is not fetched, or whose earlier merges cannot be read, is exit 2.

Stdlib only, so it runs under `uv run --no-project` (CI's interpreter).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import changes  # noqa: E402
import floors  # noqa: E402
import version_surfaces as vs  # noqa: E402
from forge_env import credential_free_env  # noqa: E402

REPO = Path(__file__).resolve().parent.parent

VERSION_REQUIRED_EXACT = {
    "scripts/install.sh",
    "scripts/validate-plans.sh",
}

# Dependabot bumps these pins with the workflows and cannot write a fragment (gh#1974). The
# bump ships with the next release, like a bump of super-fr's own workflows.
NO_FRAGMENT_EXACT = {"packages/fr/src/fr/acceptance/action-pins/github-actions.yml"}

# Basenames of every file `version_surfaces()` may read. Only a superset filter
# for materialising a ref: which of them are surfaces stays version_surfaces'
# decision, so the surface list itself is not duplicated here.
_SURFACE_BASENAMES = {
    "pyproject.toml",
    "package.json",
    "plugin.json",
    "marketplace.json",
    "uv.lock",
}


def requires_bump(path: str) -> bool:
    if path in VERSION_REQUIRED_EXACT:
        return True
    if path in NO_FRAGMENT_EXACT:
        return False
    if re.match(r"plugins/[^/]+/skills/", path) or path.startswith("plugins/super-fr/rules/"):
        return True
    return path.startswith("packages/") and "/src/" in path


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True,
        env=credential_free_env(),
    ).stdout  # fmt: skip


def _show(repo: Path, ref: str, path: str) -> str | None:
    """`path`'s text at `ref`, or None when it does not exist there."""
    result = subprocess.run(
        ["git", "show", f"{ref}:{path}"], cwd=repo, capture_output=True, text=True,
        env=credential_free_env(),
    )  # fmt: skip
    return result.stdout if result.returncode == 0 else None


@dataclass(frozen=True)
class Diff:
    """What the PR changed, read once and shared by rules 1, 2 and 3.

    `base` is the merge base, `status` maps each changed path to its status
    (A, M, D, T). File contents come from git at `base` / `HEAD`, never the
    working tree, so an uncommitted edit cannot make a red PR look green.
    """

    repo: Path
    base: str
    status: dict[str, str]

    def present(self) -> list[str]:
        """Changed paths that still exist at HEAD."""
        return [p for p, s in self.status.items() if s != "D"]

    def before(self, path: str) -> str | None:
        return None if self.status.get(path) == "A" else _show(self.repo, self.base, path)

    def after(self, path: str) -> str:
        text = _show(self.repo, "HEAD", path)
        if text is None:
            raise FileNotFoundError(f"{path} is not in HEAD")
        return text


def read_diff(repo: Path, base_ref: str) -> Diff:
    """The one diff reader: merge base plus name-status of `<base_ref>...HEAD`."""
    base = _git(repo, "merge-base", base_ref, "HEAD").strip()
    status: dict[str, str] = {}
    for line in _git(repo, "diff", "--name-status", "--no-renames", base, "HEAD").splitlines():
        if line.strip():
            code, path = line.split("\t", 1)
            status[path] = code[0]
    return Diff(repo, base, status)


def surfaces_at(
    repo: Path, ref: str, *, tolerate_missing: bool = False
) -> dict[tuple[str, str], str]:
    """`version_surfaces()` at `ref`: its surface files materialised into a temp dir."""
    names = _git(repo, "ls-tree", "-r", "--name-only", ref).splitlines()
    with tempfile.TemporaryDirectory(prefix="fr-surfaces-") as tmp:
        root = Path(tmp)
        for name in names:
            if name.rsplit("/", 1)[-1] in _SURFACE_BASENAMES:
                text = _show(repo, ref, name)
                if text is not None:
                    (root / name).parent.mkdir(parents=True, exist_ok=True)
                    (root / name).write_text(text)
        return {
            (s.file, s.locator): s.value
            for s in vs.version_surfaces(root, tolerate_missing=tolerate_missing)
        }


def base_version(surfaces: dict[tuple[str, str], str]) -> str:
    return surfaces[(vs.ROOT_PYPROJECT, "project.version")]


def fragment_slug(repo: Path) -> str:
    branch = os.environ.get("GITHUB_HEAD_REF") or ""
    if not branch:
        branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if not branch or branch == "HEAD":
        return "<branch-slug>"
    return branch.replace("/", "-")


class GateEnvError(Exception):
    """The checkout cannot answer the gate's question (exit 2, not a PR failure)."""


FR_REF = "refs/remotes/origin/fr"
SWITCH_REF = "refs/remotes/origin/fr-config"


names_quiet = changes.names_quiet


def is_quiet(repo: Path) -> bool:
    """The repo's placement is quiet: `origin/fr-config:.fr/settings.yaml` says so."""
    return changes.is_quiet(repo)


def head_branch(repo: Path) -> str | None:
    branch = os.environ.get("GITHUB_HEAD_REF") or ""
    if not branch:
        branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    return None if not branch or branch == "HEAD" else branch


def _event_pr() -> dict[str, object] | None:
    """The `pull_request` of the Actions event (`GITHUB_EVENT_PATH`), None outside one."""
    import json

    path = os.environ.get("GITHUB_EVENT_PATH") or ""
    try:
        doc = json.loads(Path(path).read_text()) if path else None
    except OSError, ValueError:
        raise GateEnvError(f"the Actions event file {path} cannot be read") from None
    pr = doc.get("pull_request") if isinstance(doc, dict) else None
    return pr if isinstance(pr, dict) else None


def head_key(repo: Path) -> str | None:
    """The key the PR's fragment is filed under (p5-r1): its head branch, or `<owner>:<branch>`
    when the event names a head repository other than the base's (a fork; a deleted fork's
    head repository is null, and counts as one)."""
    branch = head_branch(repo)
    pr = _event_pr()
    if branch is None or pr is None:
        return branch
    head, base = pr.get("head"), pr.get("base")
    head_repo = head.get("repo") if isinstance(head, dict) else None
    base_repo = base.get("repo") if isinstance(base, dict) else None
    same = (
        isinstance(head_repo, dict)
        and isinstance(base_repo, dict)
        and head_repo.get("full_name") == base_repo.get("full_name")
    )
    if same:
        return branch
    user = head.get("user") if isinstance(head, dict) else None
    login = user.get("login") if isinstance(user, dict) else None
    if not isinstance(login, str) or not login:
        raise GateEnvError("the fork PR's head owner cannot be read from the Actions event")
    return f"{login}:{branch}"


def merged_from_head(repo: Path, head: str) -> list[dict[str, object]]:
    """The PRs merged from a head branch named *head*, at any time, read with `gh` (CI gives
    the job `GH_TOKEN`); `GateEnvError` when they cannot be read (p5-r2)."""
    import json

    fields = "number,mergedAt,headRefName,isCrossRepository,headRepositoryOwner"
    args = ["gh", "pr", "list", "--state", "merged", "--head", head, "--limit", "1000",
            "--json", fields]  # fmt: skip
    slug = os.environ.get("GITHUB_REPOSITORY") or ""
    if slug:
        args += ["--repo", slug]
    try:
        done = subprocess.run(args, cwd=repo, capture_output=True, text=True, check=False)
        prs = json.loads(done.stdout or "[]") if done.returncode == 0 else None
    except OSError, ValueError:
        prs = None
        done = None
    if not isinstance(prs, list) or not all(isinstance(p, dict) for p in prs):
        why = (done.stderr or done.stdout).strip()[:200] if done is not None else "no `gh`"
        raise GateEnvError(
            f"the PRs merged from {head!r} cannot be read, so the fragment's freshness cannot "
            f"be told (`gh` with GH_TOKEN): {why}"
        )
    if len(prs) >= 1000:
        raise GateEnvError(f"the PRs merged from {head!r} reached the read's limit")
    return [p for p in prs if p.get("headRefName") == head]


def read_feature_fragment(repo: Path) -> tuple[str, changes.Fragment | None, str | None]:
    """`(head key, its fragment on origin/fr or None, why invalid or stale or None)`; raises
    `GateEnvError` when the head, `origin/fr` or the head's earlier merges cannot be read.
    A fragment last changed at or before the previous merge of a PR from the same head is
    that PR's, not this one's (p5-r2)."""
    key = head_key(repo)
    if key is None:
        raise GateEnvError(
            "the PR's head branch is unknown (HEAD is detached and GITHUB_HEAD_REF is unset)"
        )
    if (
        subprocess.run(
            ["git", "rev-parse", "--verify", "-q", f"{FR_REF}^{{commit}}"],
            cwd=repo,
            capture_output=True,
            env=credential_free_env(),
        ).returncode
        != 0
    ):
        raise GateEnvError(
            f"this repo is quiet but origin/fr is not fetched; run `git fetch origin fr` "
            f"(`fetch-depth: 0` in CI) to read the fragment of {key}"
        )
    try:
        changes.fr_fragment_path(key)
    except changes.FragmentError as exc:
        return key, None, str(exc)
    try:
        rel = changes.fragment_path_at(repo, FR_REF, key)
    except changes.GitReadError as exc:
        raise GateEnvError(f"the fragment of {key} could not be read on {FR_REF}: {exc}") from exc
    text = None if rel is None else _show(repo, FR_REF, rel)
    if rel is None or text is None:
        return key, None, None
    try:
        bump, summary = changes.parse_fr_text(text, f"origin/fr:{rel}")
    except changes.FragmentError as exc:
        return key, None, str(exc)
    previous = changes.previous_merge(merged_from_head(repo, key.rpartition(":")[2]), key, None)
    if not changes.is_fresh(changes.last_change(repo, FR_REF, rel), previous):
        return key, None, None  # the earlier PR's: this one still needs its own
    return key, changes.Fragment(Path(rel), bump, summary, literal=True), None


def check_quiet_fragment(
    diff: Diff, found: tuple[str, changes.Fragment | None, str | None]
) -> tuple[list[str], list[changes.Fragment]]:
    """Rule 1 under quiet: a bump-required path needs the head branch's fragment on `fr`."""
    branch, fragment, invalid = found
    required = [p for p in diff.status if requires_bump(p)]
    if invalid is not None:
        return [f"invalid fragment — {invalid}"], []
    if required and fragment is None:
        lines = [
            "user-observable changes need a change fragment in the feature's root on `fr`.",
            f'  fix: run `fr change add --bump patch --summary "<one line>" --branch {branch}` '
            "(minor or major if warranted; the branch may be omitted in its own workspace, "
            "and a fork's head is `<owner>:<branch>`). A fragment the previous PR from this "
            "head wrote does not count: write this PR's own.",
            *_rerun_line(),
            "  paths requiring a release:",
            *(f"    - {p}" for p in required),
        ]
        return ["\n".join(lines)], []
    return [], [fragment] if fragment is not None else []


def _rerun_line() -> list[str]:
    """How to re-run this job once the fragment is on `fr`: writing it pushes `fr` alone, so
    no new run starts on the PR (p5-r9)."""
    run = os.environ.get("GITHUB_RUN_ID") or ""
    how = f"`gh run rerun {run} --failed`" if run.isdigit() else "re-run the failed job"
    return [f"  then: {how} (a write to `fr` starts no run on the PR)"]


def check_fragments(diff: Diff) -> tuple[list[str], list[changes.Fragment]]:
    """Rule 1. Returns (errors, the valid fragments this diff adds)."""
    errors: list[str] = []
    added: list[changes.Fragment] = []
    for path in diff.present():
        if not changes.is_fragment_path(path):
            continue
        try:
            bump, summary = changes.parse_text(diff.after(path), path)
        except changes.FragmentError as exc:
            errors.append(f"invalid fragment — {exc}")
            continue
        if diff.status[path] == "A":
            added.append(changes.Fragment(diff.repo / path, bump, summary))

    required = [p for p in diff.status if requires_bump(p)]
    if required and not added:
        slug = fragment_slug(diff.repo)
        lines = [
            "user-observable changes need a change fragment added by this PR "
            "(modifying an existing one does not count).",
            f"  fix: add .changes/{slug}.yaml with bump: patch "
            "(or minor/major if warranted) and a one-line summary",
            "  paths requiring a release:",
            *(f"    - {p}" for p in required),
        ]
        errors.append("\n".join(lines))
    return errors, added


def check_versions(base: dict[tuple[str, str], str], head: dict[tuple[str, str], str]) -> list[str]:
    """Rule 2: no surface value changes; an added surface equals the base version."""
    version = base_version(base)
    bad: list[str] = []
    for (file, locator), value in head.items():
        before = base.get((file, locator))
        if before is None and value != version:
            bad.append(f"    - {file} ({locator}): added at {value}, base version is {version}")
        elif before is not None and value != before:
            bad.append(f"    - {file} ({locator}): {before} -> {value}")
    if not bad:
        return []
    return [
        "\n".join(
            [
                "this PR changes a version value; PRs never edit a version.",
                "  fix: revert the version edit — main assigns the number",
                *bad,
            ]
        )
    ]


def check_floors(diff: Diff, base: str, predicted: str) -> list[str]:
    """Rule 3: an added floor newer than base must name the predicted release."""
    bad: list[str] = []
    for path in diff.present():
        if not floors.is_floor_path(path):
            continue
        for floor in floors.new_floors(diff.before(path), diff.after(path)):
            if not floors.lower_bound_ok(floor.lower, base, predicted):
                bad.append(
                    f"    - {path}:{floor.line}: >={floor.lower} names an unreleased version; "
                    f"this PR releases as {predicted} (base {base} + its fragment)"
                )
    if not bad:
        return []
    return [
        "\n".join(
            [
                "an fr_version floor names a release other than the one this PR predicts.",
                f"  fix: floor it at >={predicted}, or change the fragment's bump",
                *bad,
            ]
        )
    ]


def check(repo: Path, base_ref: str) -> list[str]:
    """Every gate failure for `<base_ref>...HEAD` in `repo`; empty means pass."""
    repo = Path(repo)
    diff = read_diff(repo, base_ref)
    if is_quiet(repo):
        errors, added = check_quiet_fragment(diff, read_feature_fragment(repo))
    else:
        errors, added = check_fragments(diff)
    base_surfaces = surfaces_at(repo, diff.base, tolerate_missing=True)
    errors += check_versions(base_surfaces, surfaces_at(repo, "HEAD"))
    base = base_version(base_surfaces)
    predicted = changes.bumped(base, changes.aggregate(added))
    errors += check_floors(diff, base, predicted)
    return errors


def main(argv: list[str] | None = None, repo: Path | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(
            "usage: uv run --no-project python scripts/check-change-fragment.py <base-ref>",
            file=sys.stderr,
        )
        return 2
    try:
        errors = check(repo or REPO, args[0])
    except GateEnvError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if not errors:
        print("ok — change-fragment gate passed")
        return 0
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
