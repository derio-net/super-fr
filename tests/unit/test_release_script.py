"""`scripts/release.py` (spec 2026-09-26-version-bump-churn §3.C, §3.E, §5, §7 items 4-5).

Every case runs in temp git repos under `tmp_path` — a bare `origin` plus a
working clone seeded with a minimal copy of the version surfaces — never this
checkout. The bump, the `uv lock --check` and every `gh` call are injected, so
no real `uv` or `gh` runs and nothing reaches a real remote.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.release_status import hold_verdict

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "release.py"
spec = importlib.util.spec_from_file_location("release_script", SCRIPT)
assert spec and spec.loader
release = importlib.util.module_from_spec(spec)
sys.modules["release_script"] = release
spec.loader.exec_module(release)

sys.path.insert(0, str(REPO / "scripts"))
import version_surfaces as vs  # noqa: E402

BASE = "4.23.0"
BOT = "github-actions[bot]"
PLAN_META = f"{ARTIFACT_ROOT}/plans/demo/_meta.yaml"
ARCHIVED_META = f"{ARTIFACT_ROOT}/implemented/plans/old/_meta.yaml"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _lock(version: str) -> str:
    return (
        "version = 1\n"
        "\n"
        "[[package]]\n"
        'name = "demo"\n'
        f'version = "{version}"\n'
        'source = { editable = "packages/demo" }\n'
        "\n"
        "[[package]]\n"
        'name = "requests"\n'
        'version = "2.31.0"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
        "\n"
        "[[package]]\n"
        'name = "super-fr-workspace"\n'
        f'version = "{version}"\n'
        'source = { editable = "." }\n'
    )


def _seed(repo: Path, version: str = BASE) -> None:
    files = {
        "pyproject.toml": f'[project]\nname = "super-fr-workspace"\nversion = "{version}"\n',
        "packages/demo/pyproject.toml": f'[project]\nname = "demo"\nversion = "{version}"\n',
        "packages/demo/src/demo/__init__.py": 'FLOOR = ">=4.20.0,<5.0.0"\n',
        "packages/fr-opencode-plugin/package.json": json.dumps(
            {"name": "fr-opencode-plugin", "version": version}, indent=2
        )
        + "\n",
        "plugins/super-fr/.claude-plugin/plugin.json": json.dumps(
            {"name": "super-fr", "version": version}, indent=4
        )
        + "\n",
        ".claude-plugin/marketplace.json": json.dumps(
            {"plugins": [{"name": "super-fr", "version": version}]}, indent=4
        )
        + "\n",
        "uv.lock": _lock(version),
        "README.md": "# demo\n",
        ".changes/README.md": "# fragments\n",
        PLAN_META: "slug: demo\nfr_version: '>=4.20.0,<5.0.0'\nschema_version: 2\n",
        ARCHIVED_META: "slug: old\nfr_version: '>=3.0.0,<4.0.0'\n",
    }
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def _build_world(tmp: Path) -> None:
    """The template: a bare `origin` holding the seeded base release, and two clones of it,
    built with no global git identity, as the `world` fixture runs its tests."""
    import os

    seed = tmp / "seed"
    seed.mkdir()
    keep = {k: os.environ.get(k) for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")}
    os.environ["GIT_CONFIG_GLOBAL"] = str(tmp / "gitconfig")
    os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
    try:
        _git(seed, "init", "-q", "-b", "main")
        _seed(seed)
        _git(seed, "add", "-A")
        _git(seed, "commit", "-q", "-m", "base")
        _git(seed, "tag", "-a", f"v{BASE}", "-m", f"v{BASE}")
        _git(tmp, "clone", "-q", "--bare", str(seed), str(tmp / "origin.git"))
        _git(tmp, "clone", "-q", str(tmp / "origin.git"), str(tmp / "clone"))
        _git(tmp, "clone", "-q", str(tmp / "origin.git"), str(tmp / "other"))
    finally:
        for key, value in keep.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _relink_world(dest: Path) -> None:
    for name in ("clone", "other"):
        _git(dest / name, "remote", "set-url", "origin", str(dest / "origin.git"))


class World:
    """A bare origin, the release clone, and a second clone for 'other people'."""

    def __init__(self, tmp: Path) -> None:
        """The three repositories are an independent copy of the worker's template
        (`tests/unit/fixture_templates.py`, spec 2026-11-19-local-suite-cost §3.B)."""
        from tests.unit import fixture_templates

        fixture_templates.current().copy("release_world", _build_world, tmp, relink=_relink_world)
        self.origin = tmp / "origin.git"
        self.clone = tmp / "clone"
        self.other = tmp / "other"
        self.gh_calls: list[list[str]] = []
        self.missing_releases: set[str] = set()  # tags `gh release view` reports not found
        self.release_view_error: str | None = None  # any other `gh release view` failure
        self.release_create_error: str | None = None
        self.bump_calls: list[str] = []
        self.lock_ok = True
        self.test_calls: list[tuple[str, str]] = []  # (version tested, origin's version then)
        self.test_failure: str | None = None
        self.before_push: Callable[[int], None] = lambda n: None
        self.migrate_calls: list[str] = []  # the version on disk when migrate ran
        self.migrate_failure: str | None = None
        self.waiting: list[dict[str, object]] = []  # `fr release status --json`'s waiting
        self.status_calls = 0  # decisions asked of fr
        self.merged: list[dict[str, object]] = []  # what `gh pr list --state merged` reads
        self.earlier: list[dict[str, object]] = []  # merged before the last final (`--head`)
        self.head_read_fails = False
        self.read_calls: list[list[str]] = []
        self.decided: list[dict[str, object]] = []  # the JSON fr decided from
        self.hold_facts: list[dict[str, object]] = []  # the facts the hold's verdict read
        self.protection_reason: str | None = None  # why `fr-config` is unprotected, if it is

    # -- other people's pushes -------------------------------------------
    def land(self, rel: str, text: str, message: str = "a merged PR") -> None:
        """Commit `rel` in the other clone and push it to origin (a merged PR)."""
        _git(self.other, "pull", "-q", "--ff-only", "origin", "main")
        path = self.other / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        _git(self.other, "add", "-A")
        _git(self.other, "commit", "-q", "-m", message)
        _git(self.other, "push", "-q", "origin", "HEAD:main")

    def land_merge(self, pr: int, branch: str, commits: list[tuple[str, str, str]]) -> None:
        """Land *commits* (path, text, subject) on *branch* and merge it into main with a
        merge commit, as GitHub's "Create a merge commit" does: the branch commits sit on
        the merge's second parent, and their subjects may carry issue refs `(#N)`."""
        _git(self.other, "pull", "-q", "--ff-only", "origin", "main")
        _git(self.other, "checkout", "-q", "-b", branch)
        for rel, text, subject in commits:
            path = self.other / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            _git(self.other, "add", "-A")
            _git(self.other, "commit", "-q", "-m", subject)
        _git(self.other, "checkout", "-q", "main")
        message = f"Merge pull request #{pr} from o/{branch}"
        _git(self.other, "merge", "-q", "--no-ff", "-m", message, branch)
        _git(self.other, "push", "-q", "origin", "HEAD:main")

    def fragment(self, name: str, bump: str, summary: str) -> None:
        self.land(f".changes/{name}.yaml", f"bump: {bump}\nsummary: {summary}\n")

    def change(self, name: str, bump: str, summary: str) -> None:
        """A PR landing code and its fragment: an installable path moves (R16)."""
        self.land(f"packages/demo/src/demo/{name.replace('-', '_')}.py", f"# {summary}\n")
        self.fragment(name, bump, summary)

    def hold(
        self,
        state: str,
        *,
        ago: timedelta = timedelta(hours=1),
        parent: str | None = None,
        message: str | None = None,
    ) -> str:
        """Push the merge queue's hold ref to origin as another writer would, `state` with
        its last refresh *ago*; the parent is origin's main unless given. Its sha."""
        _git(self.other, "fetch", "-q", "origin")
        parent = parent or _git(self.other, "rev-parse", "origin/main").strip()
        seen = datetime.now(UTC) - ago
        stamp = "%Y-%m-%dT%H:%M:%SZ"
        text = message or (
            f"fr-hold: {state} scope s-11111111 wave 3 opened "
            f"{(seen - timedelta(hours=2)).strftime(stamp)} refreshed {seen.strftime(stamp)}"
        )
        sha = _git(self.other, "commit-tree", f"{parent}^{{tree}}", "-p", parent, "-m", text)
        sha = sha.strip()
        _git(self.other, "push", "-q", "--force", "origin", f"{sha}:refs/heads/fr-hold/queue")
        return sha

    def origin_hold(self) -> tuple[str, str] | None:
        """(sha, message) of origin's hold ref, None when it has none."""
        r = subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/heads/fr-hold/queue"],
                           cwd=self.origin, capture_output=True, text=True)  # fmt: skip
        if r.returncode != 0:
            return None
        sha = r.stdout.strip()
        return sha, _git(self.origin, "log", "-1", "--format=%B", sha).strip()

    # -- origin state ----------------------------------------------------
    def origin_show(self, path: str, ref: str = "main") -> str | None:
        r = subprocess.run(
            ["git", "show", f"{ref}:{path}"], cwd=self.origin, capture_output=True, text=True
        )
        return r.stdout if r.returncode == 0 else None

    def origin_version(self) -> str:
        text = self.origin_show("pyproject.toml")
        assert text is not None
        return text.split('version = "', 1)[1].split('"', 1)[0]

    def origin_tags(self) -> list[str]:
        return _git(self.origin, "tag", "--list").split()

    def origin_log(self, fmt: str = "%s") -> list[str]:
        return _git(self.origin, "log", f"--format={fmt}", "main").splitlines()

    # -- injected commands ------------------------------------------------
    def commands(self):  # type: ignore[no-untyped-def]
        push_count = [0]

        def bump(repo: Path, new: str) -> None:
            self.bump_calls.append(new)
            vs.write_version(repo, new)
            push_count[0] += 1
            self.before_push(push_count[0])

        def lock_check(repo: Path) -> str | None:
            return None if self.lock_ok else "uv.lock needs to be updated"

        def gh(args: list[str]) -> subprocess.CompletedProcess[str]:
            self.gh_calls.append(list(args))
            if args[:2] == ["release", "view"]:
                if self.release_view_error is not None:
                    return subprocess.CompletedProcess(
                        ["gh", *args], 1, "", self.release_view_error
                    )
                if args[2] in self.missing_releases:
                    return subprocess.CompletedProcess(["gh", *args], 1, "", "release not found")
            if args[:2] == ["release", "create"]:
                if self.release_create_error is not None:
                    return subprocess.CompletedProcess(
                        ["gh", *args], 1, "", self.release_create_error
                    )
                self.missing_releases.discard(args[2])
            return subprocess.CompletedProcess(["gh", *args], 0, "", "")

        def migrate(repo: Path) -> str | None:
            # What `fr migrate artifacts --yes` does at the bumped number: widen
            # every LIVE plan's ceiling to the installed major's (never archives).
            installed = next(iter({s.value for s in vs.version_surfaces(repo)}))
            self.migrate_calls.append(installed)
            ceiling = f"<{int(installed.split('.')[0]) + 1}.0.0"
            for meta in (repo / f"{ARTIFACT_ROOT}/plans").glob("*/_meta.yaml"):
                text = meta.read_text()
                meta.write_text(re.sub(r"<\d+\.0\.0", ceiling, text))
            return self.migrate_failure

        def test(repo: Path, new: str) -> str | None:
            self.test_calls.append((new, self.origin_version()))
            assert {vs.spelling("x.json", s.value) for s in vs.version_surfaces(repo)} == {new}
            return self.test_failure

        def gh_read(args: list[str]) -> subprocess.CompletedProcess[str]:
            self.read_calls.append(list(args))
            if "--head" in args:  # p5-r2: every PR merged from one head, at any time
                if self.head_read_fails:
                    return subprocess.CompletedProcess(["gh", *args], 1, "", "HTTP 502")
                head = args[args.index("--head") + 1]
                prs = [p for p in [*self.earlier, *self.merged] if p.get("headRefName") == head]
                return subprocess.CompletedProcess(["gh", *args], 0, json.dumps(prs), "")
            return subprocess.CompletedProcess(["gh", *args], 0, json.dumps(self.merged), "")

        def decide(repo: Path, facts: Path) -> list[dict[str, object]]:
            self.status_calls += 1
            self.decided.append(json.loads(facts.read_text()))
            return list(self.waiting)

        def hold_decide(repo: Path, facts: Path) -> dict[str, object]:
            # fr's own verdict over the facts release.py wrote (what `fr release status
            # --from-json` runs), without the `uv run` process
            doc = json.loads(facts.read_text())
            self.hold_facts.append(doc)
            held, warnings = hold_verdict(doc["hold"])
            return {"held": None if held is None else held.to_json(), "warnings": list(warnings)}

        def protection(repo: Path) -> str | None:
            return self.protection_reason

        return release.Commands(
            protection=protection,
            bump=bump,
            lock_check=lock_check,
            gh=gh,
            test=test,
            migrate=migrate,
            gh_read=gh_read,
            decide=decide,
            hold_decide=hold_decide,
        )

    def run(self, *argv: str) -> int:
        return release.main(list(argv), repo=self.clone, commands=self.commands())


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(var, raising=False)
    # Commits in the clone use the bot identity release.py sets; the other clone
    # and the tests use `-c user.*`. No global identity is assumed.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return World(tmp_path)


def _gh_writes(world: World) -> list[list[str]]:
    """Every gh call but the read-only `release view` `finish` asks (gh#1290)."""
    return [c for c in world.gh_calls if c[:2] != ["release", "view"]]


def _release_calls(world: World) -> list[list[str]]:
    return [c for c in world.gh_calls if c[:2] == ["release", "create"]]


def _issue_calls(world: World) -> list[list[str]]:
    return [c for c in world.gh_calls if c[:2] == ["issue", "create"]]


def _arg(call: list[str], flag: str) -> str:
    return call[call.index(flag) + 1]


# -- aggregation and the release commit ------------------------------------


def test_fragments_aggregate_to_the_highest_bump_and_are_removed_in_the_release_commit(
    world: World,
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    world.fragment("feat-b", "minor", "add the feature")
    world.fragment("fix-c", "patch", "fix another thing")

    assert world.run() == 0

    assert world.origin_version() == "4.24.0"
    assert world.origin_log()[0] == "release: v4.24.0"
    author = world.origin_log("%an")[0]
    assert author == BOT
    # Fragments are gone in the SAME commit that moved the version.
    changed = _git(world.origin, "show", "--name-status", "--format=", "main").splitlines()
    assert "D\t.changes/fix-a.yaml" in changed
    assert "D\t.changes/feat-b.yaml" in changed
    assert "D\t.changes/fix-c.yaml" in changed
    assert "M\tpyproject.toml" in changed
    assert world.origin_show(".changes/README.md") is not None
    body = world.origin_log("%b")
    text = "\n".join(body)
    assert text.index("add the feature") < text.index("fix the thing")
    assert "fix another thing" in text
    # Grouped by bump: the minor heading comes before the patch heading.
    assert text.index("Minor") < text.index("Patch")
    assert "v4.24.0" in world.origin_tags()
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0"
    assert "--generate-notes" in call
    notes = _arg(call, "--notes")
    assert "add the feature" in notes and "fix the thing" in notes


def test_every_surface_moves_and_the_bump_gets_the_explicit_number(world: World) -> None:
    world.fragment("feat-x", "major", "a breaking change")
    assert world.run() == 0
    assert world.bump_calls == ["5.0.0"]
    _git(world.clone, "fetch", "-q", "origin")
    _git(world.clone, "reset", "-q", "--hard", "origin/main")
    assert {s.value for s in vs.version_surfaces(world.clone)} == {"5.0.0"}


def test_no_fragments_and_a_tagged_version_is_a_no_op(world: World) -> None:
    before = world.origin_log("%H")
    assert world.run() == 0
    assert world.origin_log("%H") == before
    assert _gh_writes(world) == []
    assert world.bump_calls == []
    assert world.origin_tags() == [f"v{BASE}"]


def test_no_fragments_and_an_untagged_version_only_tags(world: World) -> None:
    _git(world.origin, "tag", "-d", f"v{BASE}")
    before = world.origin_log("%H")
    assert world.run() == 0
    assert world.origin_log("%H") == before
    assert world.bump_calls == []
    assert world.origin_tags() == [f"v{BASE}"]
    tag_type = _git(world.origin, "cat-file", "-t", f"v{BASE}").strip()
    assert tag_type == "tag"  # annotated, as auto-tag.yml made them
    (call,) = _release_calls(world)
    assert call[2] == f"v{BASE}"
    # Not a release commit, so there are no notes to read: --generate-notes alone.
    assert "--notes" not in call and "--generate-notes" in call


def test_two_runs_back_to_back_are_safe(world: World) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    assert world.run() == 0
    head = world.origin_log("%H")
    assert world.run() == 0
    assert world.origin_log("%H") == head
    assert len(_release_calls(world)) == 1


# -- superseded, never retried (spec 2026-11-01-ci-speed §3.D, R10) ----------------


def _tip(world: World) -> str:
    return _git(world.origin, "rev-parse", "main").strip()


def test_a_push_lost_to_a_new_commit_is_superseded_and_pushes_nothing(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")

    def race(n: int) -> None:
        if n == 1:
            world.fragment("feat-late", "minor", "landed while releasing")

    world.before_push = race
    assert world.run() == 0
    # One bump, one suite, nothing pushed: the next run releases both fragments.
    assert world.bump_calls == ["4.23.1"]
    assert len(world.test_calls) == 1
    assert not any(s.startswith("release:") for s in world.origin_log())
    assert world.origin_tags() == [f"v{BASE}"]
    assert _gh_writes(world) == []
    assert world.origin_show(".changes/feat-late.yaml") is not None
    assert world.origin_show(".changes/fix-a.yaml") is not None
    assert f"superseded: main moved to {_tip(world)}" in capsys.readouterr().out


def test_a_superseded_run_with_an_explicit_version_exits_non_zero_naming_the_redispatch(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    world.before_push = lambda n: world.land(f"docs/n{n}.md", f"{n}\n")
    code = world.run("--version", "4.30.0")
    assert code == release.EXIT_SUPERSEDED
    assert world.bump_calls == ["4.30.0"]
    assert not any(s.startswith("release:") for s in world.origin_log())
    assert _gh_writes(world) == []
    captured = capsys.readouterr()
    assert f"superseded: main moved to {_tip(world)}" in captured.out
    # No later run carries the override, so the operator is told to re-dispatch it.
    assert "re-dispatch: gh workflow run release.yml -f version=4.30.0" in captured.err


def test_a_race_at_the_push_itself_is_superseded(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    monkeypatch.setattr(release, "push", lambda repo: "race")
    assert world.run() == 0
    assert world.origin_tags() == [f"v{BASE}"]
    assert _release_calls(world) == []
    assert "superseded: main moved to" in capsys.readouterr().out


def test_a_base_moved_before_publish_is_superseded_without_attempting_the_push(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    pushes: list[Path] = []
    monkeypatch.setattr(release, "push", lambda repo: pushes.append(repo) or "ok")
    world.before_push = lambda n: world.land("docs/late.md", "late\n")
    assert world.run() == 0
    assert pushes == []
    assert _gh_writes(world) == []


@pytest.mark.parametrize(
    "refusal",
    [
        # Classic branch protection.
        "error: GH006: Protected branch update failed for refs/heads/main.",
        # A ruleset — what THIS repo's `protect main` would send once it gains a
        # required-PR rule (review rp3-f1): no GH006, no "protected branch".
        "error: GH013: Repository rule violations found for refs/heads/main.\\n"
        "- Changes must be made through a pull request.",
        # Any other server-side decline: git reports it as `[remote rejected]`,
        # never as a race's plain `[rejected]`.
        "error: refusing the update",
    ],
    ids=["gh006-classic", "gh013-ruleset", "generic-remote-rejected"],
)
def test_a_protection_refusal_fails_at_once_naming_the_bypass_actor(
    world: World, capsys: pytest.CaptureFixture[str], refusal: str
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    # A pre-receive hook relays the line as `remote: error: ...`, as GitHub's reply reads.
    hook = world.origin / "hooks" / "pre-receive"
    hook.write_text(f"#!/bin/sh\nprintf '{refusal}\\n' >&2\nexit 1\n")
    hook.chmod(0o755)

    code = world.run()
    assert code != 0
    assert len(world.bump_calls) == 1  # never retried as a lost race
    err = capsys.readouterr().err
    assert "bypass actor" in err
    assert "super-fr-release" in err
    assert "FR_AUTOMATION_APP_ID" in err
    assert "protection" in err
    assert "lost the push race" not in err
    # The split protection (spec 2026-11-21-release-app-hardening R12, R14): the
    # bypass belongs on "require ci-ok", and the setup script is the new one.
    assert "'require ci-ok' ruleset" in err
    assert "never on 'protect main'" in err
    assert "scripts/setup-release-app.sh" in err
    assert "configure-main-protection" not in err


# -- refusals ----------------------------------------------------------------


def test_an_override_not_above_the_current_version_is_refused(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    for version in (BASE, "4.22.9"):
        assert world.run("--version", version) != 0
        assert "above" in capsys.readouterr().err
    assert world.bump_calls == []


def test_an_override_wins_over_the_fragments(world: World) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    assert world.run("--version", "5.0.0") == 0
    assert world.origin_version() == "5.0.0"
    assert world.origin_show(".changes/fix-a.yaml") is None


def test_an_override_with_no_fragments_releases_with_generated_notes_alone(
    world: World,
) -> None:
    assert world.run("--version", "4.23.5") == 0
    assert world.origin_version() == "4.23.5"
    (call,) = _release_calls(world)
    assert "--notes" not in call and "--generate-notes" in call


def test_a_pre_existing_tag_at_the_computed_version_is_bumped_past(world: World) -> None:
    _git(world.other, "tag", "-a", "v4.24.0", "-m", "manual")
    _git(world.other, "push", "-q", "origin", "v4.24.0")
    manual = _git(world.origin, "rev-parse", "v4.24.0").strip()
    world.fragment("feat-b", "minor", "add the feature")
    assert world.run() == 0
    assert world.origin_version() == "4.25.0"
    assert _git(world.origin, "rev-parse", "v4.24.0").strip() == manual  # never re-tagged
    assert "v4.25.0" in world.origin_tags()


def test_an_invalid_fragment_refuses_the_release(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    world.land(".changes/bad.yaml", "bump: huge\nsummary: nope\n")
    assert world.run() != 0
    err = capsys.readouterr().err
    assert "bad.yaml" in err and "bump" in err
    assert world.bump_calls == []
    assert world.origin_version() == BASE


def test_a_failing_lock_check_refuses(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    world.lock_ok = False
    assert world.run() != 0
    assert "uv.lock" in capsys.readouterr().err
    assert world.bump_calls == []
    assert world.origin_version() == BASE


@pytest.mark.parametrize(
    "stray",
    [
        ("README.md", "# demo\nsmuggled\n"),
        ("pyproject.toml", None),  # a non-version line in a surface file
    ],
    ids=["other-file", "other-line-in-a-surface"],
)
def test_a_staged_line_outside_the_version_surfaces_refuses(
    world: World, capsys: pytest.CaptureFixture[str], stray: tuple[str, str | None]
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    rel, text = stray

    def smuggle(n: int) -> None:
        path = world.clone / rel
        if text is None:
            path.write_text(path.read_text() + 'description = "smuggled"\n')
        else:
            path.write_text(text)

    world.before_push = smuggle
    assert world.run() != 0
    err = capsys.readouterr().err
    assert rel in err
    assert world.origin_version() == BASE
    assert not any(s.startswith("release:") for s in world.origin_log())


def test_a_rerun_reads_its_notes_from_the_release_commit_body(world: World) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    world.fragment("fix-a", "patch", "fix the thing")
    assert world.run() == 0
    # Simulate a run that pushed the release commit but died before tagging.
    _git(world.origin, "tag", "-d", "v4.24.0")
    world.gh_calls.clear()
    world.fragment("docs", "patch", "x")  # noise: a later PR must not change the notes
    _git(world.other, "rm", "-q", ".changes/docs.yaml")
    _git(world.other, "commit", "-q", "-m", "drop")
    _git(world.other, "push", "-q", "origin", "HEAD:main")

    assert world.run() == 0
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0"
    notes = _arg(call, "--notes")
    assert "add the feature" in notes and "fix the thing" in notes
    assert "--generate-notes" in call


# -- dry run -------------------------------------------------------------------


def test_dry_run_prints_the_bump_and_writes_nothing(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    (world.clone / ".changes").mkdir(exist_ok=True)
    (world.clone / ".changes" / "feat-b.yaml").write_text("bump: minor\nsummary: add it\n")
    status_before = _git(world.clone, "status", "--porcelain")
    head = world.origin_log("%H")
    assert world.run("--dry-run") == 0
    out = capsys.readouterr().out
    assert "4.24.0" in out and "minor" in out
    assert _git(world.clone, "status", "--porcelain") == status_before
    assert world.origin_log("%H") == head
    assert world.bump_calls == [] and _gh_writes(world) == []


# -- the release-time floor check (§3.E) ---------------------------------------


def test_a_floor_naming_the_wrong_release_still_tags_then_fails_and_files_an_issue(
    world: World,
) -> None:
    # A PR guessed 4.24.0, but a major landed with it, so this releases as 5.0.0.
    world.land(
        "packages/demo/src/demo/new.py", 'SCOPE_FR_VERSION = ">=4.24.0,<5.0.0"\n', "floor PR"
    )
    world.fragment("feat-b", "minor", "the floor's feature")
    world.fragment("big", "major", "a breaking change")

    code = world.run()
    assert code == release.EXIT_FLOOR
    assert code not in (0, 1)
    assert "v5.0.0" in world.origin_tags()  # the number itself is right, so it tags
    assert len(_release_calls(world)) == 1
    (issue,) = _issue_calls(world)
    title, body = _arg(issue, "--title"), _arg(issue, "--body")
    assert "5.0.0" in title
    assert "packages/demo/src/demo/new.py" in body
    assert ">=4.24.0" in body and ">=5.0.0" in body


def test_a_floor_naming_the_released_version_passes(world: World) -> None:
    world.land(
        "packages/demo/src/demo/new.py", 'SCOPE_FR_VERSION = ">=4.24.0,<5.0.0"\n', "floor PR"
    )
    world.fragment("feat-b", "minor", "the floor's feature")
    assert world.run() == 0
    assert _issue_calls(world) == []


def test_a_historical_floor_never_trips_the_release_check(world: World) -> None:
    world.land(
        "packages/demo/src/demo/__init__.py", 'FLOOR = ">=4.20.0,<6.0.0"  # moved\n', "reformat"
    )
    world.fragment("fix-a", "patch", "fix the thing")
    assert world.run() == 0
    assert _issue_calls(world) == []


# -- the staged tree is tested at the new version before it is pushed (#854) --


def test_the_staged_tree_is_tested_at_the_new_version_before_the_push(world: World) -> None:
    world.fragment("feat-x", "major", "a breaking change")

    assert world.run() == 0

    # Tested once, at 5.0.0, while origin still said 4.23.0: before the push.
    assert world.test_calls == [("5.0.0", BASE)]
    assert world.origin_version() == "5.0.0"


def test_a_red_staged_tree_pushes_nothing_tags_nothing_publishes_nothing(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-x", "major", "a breaking change")
    world.test_failure = "415 failed, 3101 passed"
    before = world.origin_log("%H")

    assert world.run() == release.EXIT_REFUSED

    err = capsys.readouterr().err
    assert "5.0.0" in err and "415 failed" in err
    assert world.origin_log("%H") == before
    assert world.origin_tags() == [f"v{BASE}"]
    assert _release_calls(world) == []


def test_no_release_commit_means_no_test_run(world: World) -> None:
    assert world.run() == 0
    assert world.test_calls == []


def test_a_superseded_run_tests_once_and_never_retests(world: World) -> None:
    world.fragment("fix-a", "patch", "fix the thing")

    def race(n: int) -> None:
        if n == 1:
            world.fragment("feat-b", "minor", "add the feature")

    world.before_push = race
    assert world.run() == 0
    assert world.test_calls == [("4.23.1", BASE)]


# -- the default test command ---------------------------------------------------


class _FakeRun:
    """Stands in for subprocess.run: `fr` reports `installed`, pytest exits `rc`."""

    def __init__(self, installed: str, rc: int = 0, tail: str = "3516 passed") -> None:
        self.installed, self.rc, self.tail = installed, rc, tail
        self.calls: list[list[str]] = []
        self.envs: list[object] = []

    def __call__(self, cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        self.calls.append(list(cmd))
        self.envs.append(kw.get("env"))
        if "pytest" in cmd:
            return subprocess.CompletedProcess(cmd, self.rc, f"...\n{self.tail}\n", "")
        return subprocess.CompletedProcess(cmd, 0, f"{self.installed}\n", "")


def test_the_default_test_command_runs_the_suite_against_the_locked_env(tmp_path: Path) -> None:
    run = _FakeRun("5.0.0")

    assert release._run_staged_tests(tmp_path, "5.0.0", run=run) is None

    pytest_call = next(c for c in run.calls if "pytest" in c)
    assert pytest_call[:3] == ["uv", "run", "--locked"]
    # The version probe runs first: never a green suite at the wrong number.
    assert "pytest" not in run.calls[0]


def test_the_default_test_command_refuses_an_env_still_at_the_old_version(
    tmp_path: Path,
) -> None:
    run = _FakeRun("4.40.1")

    failure = release._run_staged_tests(tmp_path, "5.0.0", run=run)

    assert failure is not None and "4.40.1" in failure and "5.0.0" in failure
    assert not any("pytest" in c for c in run.calls)


def test_the_default_test_command_reports_the_pytest_tail_when_red(tmp_path: Path) -> None:
    run = _FakeRun("5.0.0", rc=1, tail="415 failed, 3101 passed")

    failure = release._run_staged_tests(tmp_path, "5.0.0", run=run)

    assert failure is not None and "415 failed" in failure


# -- a major migrates this repo's own live plans in the release commit (#861) ---


def test_a_major_release_widens_the_live_plans_ceiling_in_the_release_commit(
    world: World,
) -> None:
    world.fragment("feat-x", "major", "a breaking change")

    assert world.run() == 0

    # Migrated AT the new number, so the repair widens to the new major's ceiling.
    assert world.migrate_calls == ["5.0.0"]
    assert "'>=4.20.0,<6.0.0'" in (world.origin_show(PLAN_META) or "")
    # Archives record what shipped: never rewritten.
    assert "<4.0.0" in (world.origin_show(ARCHIVED_META) or "")
    assert world.origin_log()[0] == "release: v5.0.0"


def test_a_minor_release_migrates_nothing_and_still_releases(world: World) -> None:
    world.fragment("feat-b", "minor", "add the feature")

    assert world.run() == 0

    assert world.migrate_calls == ["4.24.0"]
    assert "'>=4.20.0,<5.0.0'" in (world.origin_show(PLAN_META) or "")


def test_a_failed_migration_refuses_the_release(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-x", "major", "a breaking change")
    world.migrate_failure = f"FAILED: {ARTIFACT_ROOT}/plans/demo/_meta.yaml"
    before = world.origin_log("%H")

    assert world.run() == release.EXIT_REFUSED

    assert "demo/_meta.yaml" in capsys.readouterr().err
    assert world.origin_log("%H") == before
    assert world.test_calls == []


@pytest.mark.parametrize(
    "edit",
    [
        ("fr_version: '>=4.20.0,<5.0.0'", "fr_version: '>=4.0.0,<6.0.0'"),  # the floor moved
        ("fr_version: '>=4.20.0,<5.0.0'", "fr_version: '>=4.20.0,<7.0.0'"),  # not the new major
        ("slug: demo", "slug: smuggled"),  # another line of a plan
    ],
    ids=["floor", "wrong-ceiling", "other-line"],
)
def test_a_plan_edit_other_than_the_ceiling_widening_refuses(
    world: World, capsys: pytest.CaptureFixture[str], edit: tuple[str, str]
) -> None:
    world.fragment("feat-x", "major", "a breaking change")

    def smuggle(n: int) -> None:
        path = world.clone / PLAN_META
        path.write_text(path.read_text().replace(*edit))

    world.before_push = smuggle  # runs inside bump, before migrate and the check
    original = world.commands()

    def migrate_nothing(repo: Path) -> str | None:  # leave the smuggled edit as-is
        return None

    cmds = release.Commands(
        bump=original.bump,
        lock_check=original.lock_check,
        gh=original.gh,
        test=original.test,
        migrate=migrate_nothing,
        gh_read=original.gh_read,
        decide=original.decide,
    )
    assert release.main([], repo=world.clone, commands=cmds) != 0

    assert PLAN_META in capsys.readouterr().err
    assert world.origin_version() == BASE


def test_widening_an_archived_plan_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-x", "major", "a breaking change")

    def smuggle(n: int) -> None:
        path = world.clone / ARCHIVED_META
        path.write_text(path.read_text().replace("<4.0.0", "<6.0.0"))

    world.before_push = smuggle
    assert world.run() != 0

    assert ARCHIVED_META in capsys.readouterr().err
    assert world.origin_version() == BASE


def test_the_default_migrate_command_applies_fr_migrate_in_the_locked_env(
    tmp_path: Path,
) -> None:
    run = _FakeRun("5.0.0")

    assert release._run_migrate(tmp_path, run=run) is None

    assert run.calls == [["uv", "run", "--locked", "fr", "migrate", "artifacts", "--yes"]]


def test_the_default_migrate_command_reports_a_failure(tmp_path: Path) -> None:
    def run(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 2, "  FAILED: plans/x/_meta.yaml\n", "boom")

    failure = release._run_migrate(tmp_path, run=run)

    assert failure is not None and "plans/x/_meta.yaml" in failure and "boom" in failure


# The allowlist checked against what the REAL repair writes, not a fake's regex.
@pytest.mark.parametrize(
    "line",
    [
        "fr_version: '>=4.20.0,<5.0.0'",
        'fr_version: ">=4.20.0,<5.0.0"',
        "fr_version: '>=4.20.0, <5.0.0'",
        "fr_version: '>= 4.20, < 5.0.0'",
        "fr_version: '>=4.20.0,<=4.99.0'",
        "fr_version: '>=4.20.0,<5.0.0,!=4.21.0'",
    ],
)
def test_the_real_ceiling_repair_output_is_admitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, line: str
) -> None:
    from fr.artifacts import fr_version
    from packaging.version import Version

    monkeypatch.setattr(fr_version, "installed_fr_version", lambda: Version("5.0.0"))
    meta = tmp_path / "_meta.yaml"
    meta.write_text(f"slug: demo\n{line}\n")

    fr_version.widen(meta)

    after = meta.read_text().splitlines()[1]
    assert after != line
    assert release._plan_ceiling_widened([line], [after], "5.0.0")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("fr_version: '>=4.20.0,<9.0.0'", "fr_version: '>=4.20.0,<6.0.0'"),  # a narrowing
        ("fr_version: '>=4.20.0,<6.0.0'", "fr_version: '>=4.20.0,<6.0.0 '"),  # trail moved
        ("fr_version: '>=4.20.0'", "fr_version: '>=4.20.0,<6.0.0'"),  # a ceiling added
        ("fr_version: '>=4.20.0,<5.0.0'", 'fr_version: ">=4.20.0,<6.0.0"'),  # quoting moved
        ("slug: demo", "slug: other"),  # not an fr_version line
    ],
    ids=["narrowing", "trail", "added-ceiling", "quoting", "other-key"],
)
def test_anything_but_a_ceiling_widening_is_refused(before: str, after: str) -> None:
    assert not release._plan_ceiling_widened([before], [after], "5.0.0")


def test_two_changed_plan_lines_are_refused() -> None:
    lines = ["fr_version: '>=4.20.0,<5.0.0'", "fr_version: '>=4.20.0,<5.0.0'"]
    widened = [s.replace("<5.0.0", "<6.0.0") for s in lines]
    assert not release._plan_ceiling_widened(lines, widened, "5.0.0")


def test_adding_or_deleting_a_live_plan_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-x", "major", "a breaking change")

    def smuggle(n: int) -> None:
        (world.clone / PLAN_META).unlink()
        extra = world.clone / f"{ARTIFACT_ROOT}/plans/new/_meta.yaml"
        extra.parent.mkdir(parents=True)
        extra.write_text("fr_version: '>=5.0.0,<6.0.0'\n")

    world.before_push = smuggle
    assert world.run() != 0

    err = capsys.readouterr().err
    assert f"{PLAN_META} (D)" in err and "plans/new/_meta.yaml (A)" in err
    assert world.origin_version() == BASE


# -- a PR that merged past an artifact-version bump: the release migrates its stamps ---
#
# The #1058 release: #1041 moved the `run` and `usage` stamps and migrated main's own
# artifacts; #1058, tested against the main before it, merged afterwards carrying
# its run cursor and usage file at the old stamps. The release's own `fr migrate
# artifacts --yes` then rewrote both stamp lines and verify_staged refused them,
# so nothing released. A stamp-only rewrite of a LIVE artifact is as mechanical
# as a widened plan ceiling, and the staged tree is still tested before the push.

RUN_CURSOR = f"{ARTIFACT_ROOT}/runs/2026-10-06-feat-x.yaml"
USAGE_FILE = f"{ARTIFACT_ROOT}/usage/2026-10-06-feat-x.yaml"
DEBUG_JOURNAL = f"{ARTIFACT_ROOT}/journals/debug/2026-10-06-x.md"
ARCHIVED_RUN = f"{ARTIFACT_ROOT}/implemented/runs/2026-09-01-old.yaml"


def _migrating(world: World, rewrite: Callable[[Path], None]) -> release.Commands:
    original = world.commands()

    def migrate(repo: Path) -> str | None:
        failure = original.migrate(repo)
        rewrite(repo)
        return failure

    return release.Commands(
        bump=original.bump,
        lock_check=original.lock_check,
        gh=original.gh,
        test=original.test,
        migrate=migrate,
        gh_read=original.gh_read,
        decide=original.decide,
    )


def _bump_stamps(repo: Path) -> None:
    for rel, old, new in (
        (RUN_CURSOR, "schema_version: 8\n", "schema_version: 9\n"),
        (USAGE_FILE, "schema_version: 1\n", "schema_version: 2\n"),
        (DEBUG_JOURNAL, "<!-- fr:journal-schema=2 -->", "<!-- fr:journal-schema=3 -->"),
    ):
        path = repo / rel
        path.write_text(path.read_text().replace(old, new, 1))


def _land_stale_artifacts(world: World) -> None:
    world.land(RUN_CURSOR, "schema_version: 8\nrun: 2026-10-06-feat-x\nbranch: feat/x\n")
    world.land(USAGE_FILE, "schema_version: 1\nrun: 2026-10-06-feat-x\ncaptures: []\n")
    world.land(DEBUG_JOURNAL, "<!-- fr:journal-schema=2 -->\n# x\n\nbody\n")


def test_a_stamp_only_migration_of_live_artifacts_rides_the_release_commit(
    world: World,
) -> None:
    _land_stale_artifacts(world)
    world.fragment("feat-b", "minor", "add the feature")

    cmds = _migrating(world, _bump_stamps)
    assert release.main([], repo=world.clone, commands=cmds) == 0

    assert world.origin_log()[0] == "release: v4.24.0"
    assert (world.origin_show(RUN_CURSOR) or "").startswith("schema_version: 9\n")
    assert (world.origin_show(USAGE_FILE) or "").startswith("schema_version: 2\n")
    assert (world.origin_show(DEBUG_JOURNAL) or "").startswith("<!-- fr:journal-schema=3 -->")
    assert world.test_calls  # the migrated tree was still tested before the push


def test_inserting_a_missing_stamp_rides_the_release_commit(world: World) -> None:
    world.land(USAGE_FILE, "run: 2026-10-06-feat-x\ncaptures: []\n")
    world.fragment("feat-b", "minor", "add the feature")

    def insert(repo: Path) -> None:
        path = repo / USAGE_FILE
        path.write_text("schema_version: 2\n" + path.read_text())

    assert release.main([], repo=world.clone, commands=_migrating(world, insert)) == 0
    assert (world.origin_show(USAGE_FILE) or "").startswith("schema_version: 2\n")


@pytest.mark.parametrize(
    ("rel", "old", "new"),
    [
        (RUN_CURSOR, "branch: feat/x\n", "branch: feat/y\n"),  # a body line
        (RUN_CURSOR, "schema_version: 8\n", "schema_version: 7\n"),  # a stamp moving down
        (RUN_CURSOR, "schema_version: 8\n", "schema_version: 9\nextra: 1\n"),  # stamp + body
        (ARCHIVED_RUN, "schema_version: 4\n", "schema_version: 9\n"),  # an archive
        ("README.md", "# demo\n", "schema_version: 2\n# demo\n"),  # not an artifact
    ],
    ids=["body-line", "stamp-down", "stamp-plus-body", "archived", "not-an-artifact"],
)
def test_a_migration_beyond_a_live_stamp_refuses(
    world: World, capsys: pytest.CaptureFixture[str], rel: str, old: str, new: str
) -> None:
    _land_stale_artifacts(world)
    world.land(ARCHIVED_RUN, "schema_version: 4\nrun: old\n")
    world.fragment("feat-b", "minor", "add the feature")

    def rewrite(repo: Path) -> None:
        path = repo / rel
        path.write_text(path.read_text().replace(old, new, 1))

    assert release.main([], repo=world.clone, commands=_migrating(world, rewrite)) != 0

    assert rel in capsys.readouterr().err
    assert world.origin_version() == BASE


FRAGMENT = "docs/acceptance/features/2026-11-04-repo-feature-settings.yaml"
RECORD = f"{ARTIFACT_ROOT}/runs/2026-10-06-feat-x.records/deliver.yaml"


@pytest.mark.parametrize(
    ("rel", "before", "after"),
    [
        (FRAGMENT, "schema_version: 1\nrows: []\n", "schema_version: 2\nrows: []\n"),
        (RECORD, "schema_version: 7\nstep: deliver\n", "schema_version: 8\nstep: deliver\n"),
        (
            USAGE_FILE,
            "---\n# usage\nrun: x\n",
            "---\n# usage\nschema_version: 2\nrun: x\n",
        ),  # inserted after the leading document marker and comments, as the writer does
    ],
    ids=["fragment", "record", "insert-after-header"],
)
def test_more_live_stamp_moves_ride_the_release_commit(
    world: World, rel: str, before: str, after: str
) -> None:
    world.land(rel, before)
    world.fragment("feat-b", "minor", "add the feature")

    def rewrite(repo: Path) -> None:
        (repo / rel).write_text(after)

    assert release.main([], repo=world.clone, commands=_migrating(world, rewrite)) == 0
    assert world.origin_show(rel) == after


@pytest.mark.parametrize(
    ("rel", "before", "after"),
    [
        (RUN_CURSOR, "schema_version: 8\nrun: x\n", "<!-- fr:journal-schema=9 -->\nrun: x\n"),
        (
            DEBUG_JOURNAL,
            "<!-- fr:journal-schema=2 -->\n# x\n",
            "schema_version: 3\n# x\n",
        ),  # a YAML stamp in a journal
        (
            USAGE_FILE,
            "schema_version: 1\nrun: x\n",
            "schema_version: 1\nrun: x\nschema_version: 2\n",
        ),
        (USAGE_FILE, "run: x\ncaptures: []\n", "run: x\nschema_version: 2\ncaptures: []\n"),
        (RUN_CURSOR, "schema_version: 8\nrun: x\n", "run: x\nschema_version: 9\n"),
        (
            f"{ARTIFACT_ROOT}/journals/implemented/old.md",
            "<!-- fr:journal-schema=2 -->\n# x\n",
            "<!-- fr:journal-schema=3 -->\n# x\n",
        ),
    ],
    ids=[
        "journal-stamp-in-yaml",
        "yaml-stamp-in-journal",
        "duplicate-stamp",
        "inserted-below-a-key",
        "moved-below-a-key",
        "implemented-journal",
    ],
)
def test_a_stamp_change_that_is_not_the_writers_refuses(
    world: World, capsys: pytest.CaptureFixture[str], rel: str, before: str, after: str
) -> None:
    world.land(rel, before)
    world.fragment("feat-b", "minor", "add the feature")

    def rewrite(repo: Path) -> None:
        (repo / rel).write_text(after)

    assert release.main([], repo=world.clone, commands=_migrating(world, rewrite)) != 0
    assert rel in capsys.readouterr().err
    assert world.origin_version() == BASE


def test_a_crlf_artifacts_stamp_move_rides_the_release_commit(world: World) -> None:
    world.land(USAGE_FILE, "schema_version: 1\r\nrun: x\r\n")
    world.fragment("feat-b", "minor", "add the feature")

    def rewrite(repo: Path) -> None:
        (repo / USAGE_FILE).write_bytes(b"schema_version: 2\r\nrun: x\r\n")

    assert release.main([], repo=world.clone, commands=_migrating(world, rewrite)) == 0


def test_a_change_hidden_behind_a_unicode_line_separator_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    # splitlines() would cut the added line at U+2028 and never check its tail.
    world.land(RUN_CURSOR, "schema_version: 8\nrun: x\n")
    world.fragment("feat-b", "minor", "add the feature")

    def rewrite(repo: Path) -> None:
        (repo / RUN_CURSOR).write_text("schema_version: 9 branch: smuggled\nrun: x\n")

    assert release.main([], repo=world.clone, commands=_migrating(world, rewrite)) != 0
    assert RUN_CURSOR in capsys.readouterr().err


# -- no credential is readable by the staged tests (spec 2026-10-11 §F) ----------


def test_the_staged_test_subprocess_env_carries_no_forge_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN"):
        monkeypatch.setenv(var, "secret")
    monkeypatch.setenv("KEEP_ME", "1")
    run = _FakeRun("5.0.0")

    assert release._run_staged_tests(tmp_path, "5.0.0", run=run) is None

    assert len(run.envs) == 2  # the probe and the suite
    for env in run.envs:
        assert isinstance(env, dict)
        assert not {"GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN"} & set(env)
        assert env["KEEP_ME"] == "1"


def test_pushes_authenticate_only_their_own_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []

    def fake(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(release.subprocess, "run", fake)
    release.push(tmp_path)
    release._git(tmp_path, "status")

    auth = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]
    assert seen[0][1:5] == auth and "push" in seen[0]
    assert "credential.helper=!gh auth git-credential" not in seen[1]


# -- release gating: an RC while a post-merge gate waits (exit-gates R20) ----------

WAITS = [{"number": 9, "gates": ["tester"], "owed_rows": {"tester": ["row-a"]}}]


def _surface_values(world: World) -> set[str]:
    _git(world.clone, "fetch", "-q", "origin")
    _git(world.clone, "reset", "-q", "--hard", "origin/main")
    return {s.value for s in vs.version_surfaces(world.clone)}


def test_something_waits_cuts_an_rc_that_consumes_no_fragment(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.1"
    assert world.origin_version() == "4.24.0rc1"
    assert _surface_values(world) == {"4.24.0rc1", "4.24.0-rc.1"}
    assert world.origin_show(".changes/feat-b.yaml") is not None  # not consumed
    assert "v4.24.0-rc.1" in world.origin_tags()
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0-rc.1" and "--prerelease" in call
    assert "add the feature" in _arg(call, "--notes")
    # The staged suite still runs, at the RC's own number (gh#854).
    assert world.test_calls == [("4.24.0-rc.1", BASE)]


def test_something_waits_and_nothing_new_since_the_newest_rc_is_a_no_op(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0
    head = world.origin_log("%H")
    world.gh_calls.clear()

    assert world.run() == 0

    assert world.origin_log("%H") == head
    assert _gh_writes(world) == []
    assert world.origin_tags() == sorted([f"v{BASE}", "v4.24.0-rc.1"])


def test_something_waits_and_a_new_merge_since_the_rc_cuts_the_next_rc(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0
    world.change("fix-a", "patch", "fix the thing")

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.2"
    assert "v4.24.0-rc.2" in world.origin_tags()


def _sibling_rc_tag(world: World, tag: str) -> None:
    """A hand-pushed RC tag on a commit main does not contain, with a different tree."""
    _git(world.other, "fetch", "-q", "origin")
    _git(world.other, "checkout", "-q", "-B", "sibling", "origin/main")
    path = world.other / "packages/demo/src/demo/sibling.py"
    path.write_text("# only on the sibling\n")
    _git(world.other, "add", "-A")
    _git(world.other, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    _git(world.other, "tag", "-a", tag, "-m", tag)
    _git(world.other, "push", "-q", "origin", f"refs/tags/{tag}")
    _git(world.other, "checkout", "-q", "main")


def test_gh1393_an_rc_tag_head_does_not_contain_is_not_the_since_tag(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0  # cuts v4.24.0-rc.1 on main
    _sibling_rc_tag(world, "v4.24.0-rc.5")
    head = world.origin_log("%H")
    world.gh_calls.clear()

    assert world.run() == 0

    assert world.origin_log("%H") == head  # nothing installable changed since rc.1
    assert _gh_writes(world) == []


def test_gh1393_the_next_rc_still_numbers_past_a_sibling_rc_tag(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0
    _sibling_rc_tag(world, "v4.24.0-rc.2")
    world.change("fix-a", "patch", "fix the thing")

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.3"  # rc.2 is taken


def test_gh1290_a_failed_release_create_is_retried_on_the_next_run(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.release_create_error = "HTTP 502"
    world.missing_releases = {"v4.24.0"}
    assert world.run() != 0  # the tag pushed, the Release did not
    assert "v4.24.0" in world.origin_tags()
    head = world.origin_log("%H")
    world.release_create_error = None
    world.gh_calls.clear()

    assert world.run() == 0

    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0"
    assert "add the feature" in _arg(call, "--notes")
    assert world.origin_log("%H") == head  # no new commit, no retag
    assert world.missing_releases == set()


def test_gh1290_a_tag_with_its_release_is_left_alone(world: World) -> None:
    assert world.run() == 0
    assert _release_calls(world) == []
    assert [c[:3] for c in world.gh_calls] == [["release", "view", f"v{BASE}"]]


def _concurrent_tag(world: World, tag: str, ref: str = "origin/main") -> None:
    """Another run's annotated tag, pushed to origin first."""
    _git(world.other, "fetch", "-q", "origin")
    _git(world.other, "-c", "user.name=t", "-c", "user.email=t@t", "tag", "-a", tag, "-m", tag, ref)
    _git(world.other, "push", "-q", "origin", f"refs/tags/{tag}")


def test_gh1291_losing_the_tag_race_to_an_identical_tag_is_not_a_failure(world: World) -> None:
    _git(world.clone, "pull", "-q", "--ff-only", "origin", "main")
    _concurrent_tag(world, "v4.23.1")  # same commit, its own tag object

    release.tag_and_release(world.clone, "4.23.1", world.commands())

    assert _release_calls(world) == []  # the concurrent run made the Release


def test_gh1291_a_remote_tag_on_another_commit_still_refuses(world: World) -> None:
    world.land("README.md", "# moved\n")
    _git(world.clone, "pull", "-q", "--ff-only", "origin", "main")
    _concurrent_tag(world, "v4.23.1", "origin/main~1")

    with pytest.raises(release.ReleaseError, match="git push v4.23.1 failed"):
        release.tag_and_release(world.clone, "4.23.1", world.commands())


def test_gh1290_an_unreadable_release_refuses_rather_than_guessing(world: World) -> None:
    world.release_view_error = "HTTP 401: Bad credentials"
    assert world.run() != 0
    assert _release_calls(world) == []


def test_a_bigger_bump_after_an_rc_starts_that_versions_rcs_at_one(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0
    world.change("break", "major", "a breaking change")

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v5.0.0-rc.1"


def test_nothing_waits_and_head_is_an_rc_cuts_the_final_consuming_fragments(
    world: World,
) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0
    world.waiting = []
    world.gh_calls.clear()

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0"
    assert world.origin_version() == "4.24.0"
    assert _surface_values(world) == {"4.24.0"}
    assert world.origin_show(".changes/feat-b.yaml") is None
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0" and "--prerelease" not in call
    assert "add the feature" in _arg(call, "--notes")


def test_nothing_waits_with_fragments_on_a_final_head_cuts_the_final(world: World) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    assert world.run() == 0
    assert world.origin_log()[0] == "release: v4.23.1"
    assert world.status_calls >= 1


def test_no_fragments_on_a_final_head_never_asks_what_waits(world: World) -> None:
    world.waiting = list(WAITS)
    assert world.run() == 0
    assert world.status_calls == 0
    assert world.bump_calls == []


def test_the_last_final_ignores_rc_tags(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0
    _git(world.clone, "fetch", "-q", "--tags", "origin")
    _git(world.clone, "reset", "-q", "--hard", "origin/main")

    assert release.previous_tag(world.clone) == f"v{BASE}"
    assert release.last_final(world.clone) == release.Version.parse(BASE)


def test_dry_run_says_it_would_cut_an_rc(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    world.land("packages/demo/src/demo/feat_b.py", "FEAT = 1\n")
    _git(world.clone, "pull", "-q", "--ff-only", "origin", "main")
    (world.clone / ".changes").mkdir(exist_ok=True)
    (world.clone / ".changes" / "feat-b.yaml").write_text("bump: minor\nsummary: add it\n")
    world.waiting = list(WAITS)
    assert world.run("--dry-run") == 0
    out = capsys.readouterr().out
    assert "4.24.0-rc.1" in out and "RC" in out


def test_release_py_reads_the_forge_and_hands_fr_the_facts(world: World) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    world.merged = [
        {"number": 9, "title": "t", "url": "u", "mergedAt": "2030-01-01T00:00:00Z",
         "headRefName": "feat/x", "labels": [{"name": "gate:tester"}]},
    ]  # fmt: skip
    world.waiting = list(WAITS)

    assert world.run() == 0

    (read,) = world.read_calls
    assert read[:4] == ["pr", "list", "--state", "merged"]
    search = read[read.index("--search") + 1]
    assert search.startswith("merged:>=")
    (facts,) = world.decided
    assert facts["last_final"] == f"v{BASE}"
    assert facts["prs"] == world.merged


def test_p7_r5_a_truncated_merged_pr_list_cuts_an_rc_never_a_final(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.merged = [{"number": n, "mergedAt": "2030-01-01T00:00:00Z", "labels": []}
                    for n in range(release.MERGED_PR_LIMIT)]  # fmt: skip
    assert world.run() == 0
    assert world.origin_log()[0] == "release: v4.24.0-rc.1"
    assert world.status_calls == 0
    assert "unknown" in capsys.readouterr().out


def test_p7_r5_a_failed_forge_read_cuts_an_rc_naming_the_reason(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    cmds = world.commands()
    cmds.gh_read = lambda args: subprocess.CompletedProcess(args, 1, "", "HTTP 502")
    assert release.main([], repo=world.clone, commands=cmds) == 0
    assert world.origin_log()[0] == "release: v4.24.0-rc.1"
    (call,) = _release_calls(world)
    assert "--prerelease" in call and "HTTP 502" in _arg(call, "--notes")


def test_p7_r5_an_unknown_state_with_nothing_new_since_the_rc_is_a_no_op(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    cmds = world.commands()
    cmds.gh_read = lambda args: subprocess.CompletedProcess(args, 1, "", "HTTP 502")
    assert release.main([], repo=world.clone, commands=cmds) == 0
    head = world.origin_log("%H")
    assert release.main([], repo=world.clone, commands=cmds) == 0
    assert world.origin_log("%H") == head


def test_p7_r5_a_failed_decision_cuts_an_rc(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    cmds = world.commands()

    def boom(repo: Path, facts: Path) -> list[dict[str, object]]:
        raise release.ReleaseError("fr crashed")

    cmds.decide = boom
    assert release.main([], repo=world.clone, commands=cmds) == 0
    assert world.origin_log()[0] == "release: v4.24.0-rc.1"


def test_p7_r1_an_untagged_rc_at_head_is_tagged_with_no_new_commit(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0
    head = world.origin_log("%H")
    _git(world.origin, "tag", "-d", "v4.24.0-rc.1")  # the tag push failed
    world.gh_calls.clear()

    assert world.run() == 0

    assert world.origin_log("%H") == head
    assert "v4.24.0-rc.1" in world.origin_tags()
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0-rc.1" and "--prerelease" in call


def test_p7_r6_a_removed_major_fragment_never_moves_the_version_backwards(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.change("break", "major", "a breaking change")
    world.waiting = list(WAITS)
    assert world.run() == 0
    assert world.origin_version() == "5.0.0rc1"
    _git(world.other, "pull", "-q", "--ff-only", "origin", "main")
    _git(world.other, "rm", "-q", ".changes/break.yaml")
    _git(world.other, "commit", "-q", "-m", "revert the break")
    _git(world.other, "push", "-q", "origin", "HEAD:main")
    world.waiting = []
    head = world.origin_log("%H")

    assert world.run() == 0

    assert world.origin_version() == "5.0.0rc1"
    assert world.origin_log("%H") == head
    assert "not above" in capsys.readouterr().out


def test_p7_r2_a_pr_in_git_log_but_missing_from_the_read_is_unknown_never_a_final(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.land("packages/demo/src/demo/feat_b.py", "FEAT = 1\n", "feat: b code (#42)")
    world.land(".changes/feat-b.yaml", "bump: minor\nsummary: add\n", "feat: b (#42)")
    world.merged = []  # the search index has not caught up with #42
    world.waiting = []

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.1"
    read, view = world.read_calls  # R7: the missing PR is looked up before it is called unknown
    assert read[read.index("--base") + 1] == "main"
    assert view[:3] == ["pr", "view", "42"]
    assert "#42" in capsys.readouterr().out


def test_p7_r2_a_read_covering_every_logged_pr_still_cuts_the_final(world: World) -> None:
    world.land(".changes/feat-b.yaml", "bump: minor\nsummary: add\n", "feat: b (#42)")
    world.merged = [{"number": 42, "mergedAt": "2030-01-01T00:00:00Z", "labels": []}]
    assert world.run() == 0
    assert world.origin_log()[0] == "release: v4.24.0"


def _merge_with_issue_refs(world: World) -> None:
    """#50 lands by merge commit; its branch commits cite issues #7 and #8 (gh#1333)."""
    world.land_merge(
        50,
        "feat-c",
        [
            (".changes/feat-c.yaml", "bump: minor\nsummary: c\n", "feat: c (#7)"),
            ("c.txt", "c\n", "fix: c's edge case (#8)"),
        ],
    )


def test_gh1333_issue_refs_inside_a_merged_branch_are_not_prs_so_the_final_is_cut(
    world: World,
) -> None:
    _merge_with_issue_refs(world)
    world.merged = [{"number": 50, "mergedAt": "2030-01-01T00:00:00Z", "labels": []}]

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0"


def test_gh1333_a_merge_commit_the_read_misses_is_named_by_its_pr_not_its_issues(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _merge_with_issue_refs(world)
    world.merged = []  # the search index has not caught up with #50

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.1"
    out = capsys.readouterr().out
    assert "misses #50 (" in out
    assert "#7" not in out and "#8" not in out


def test_gh1333_logged_prs_reads_the_first_parent_line_and_skips_the_release_bot(
    world: World,
) -> None:
    world.land("a.txt", "a\n", "feat: a (#42)")  # a squash merge: its title names the PR
    _merge_with_issue_refs(world)
    world.merged = [
        {"number": n, "mergedAt": "2030-01-01T00:00:00Z", "labels": []} for n in (42, 50)
    ]
    world.waiting = list(WAITS)
    assert world.run() == 0  # the bot's `release: v4.24.0-rc.1` lands on main
    _git(world.other, "pull", "-q", "--ff-only", "origin", "main")
    (world.other / "b.txt").write_text("b\n")
    _git(world.other, "add", "-A")
    _git(world.other, "-c", f"user.name={BOT}", "commit", "-q", "-m", "chore: sync (#99)")
    (world.other / "c.txt").write_text("c2\n")  # skipped by its prefix, whoever wrote it
    _git(world.other, "add", "-A")
    _git(world.other, "commit", "-q", "-m", "release: v9.9.9 (#98)")
    _git(world.other, "push", "-q", "origin", "HEAD:main")
    _git(world.clone, "pull", "-q", "--ff-only", "origin", "main")

    tag = release.last_final(world.clone)
    assert tag is not None
    assert release.logged_prs(world.clone, tag) == {42, 50}


def _closed_landing_world(
    world: World,
    state: str = "CLOSED",
    view_rc: int = 0,
    merged_at: str | None = None,
    raw: str | None = None,
) -> Any:
    """#1704 landed by a push the forge reports closed unmerged (gh#1705): its first-parent
    subject names it, `gh pr list --state merged` does not, and `gh pr view` says why."""
    world.land("a.txt", "a\n", "chore: x (#1704)")
    _git(world.clone, "pull", "-q", "--ff-only", "origin", "main")
    world.merged = []
    cmds = world.commands()
    views: list[list[str]] = []

    def gh_read(args: list[str]) -> subprocess.CompletedProcess[str]:
        if args[:2] == ["pr", "view"]:
            views.append(list(args))
            body = {"number": 1704, "state": state, "mergedAt": merged_at,
                    "labels": [{"name": "gate:tester"}]}  # fmt: skip
            out = json.dumps(body) if raw is None else raw
            return subprocess.CompletedProcess(["gh", *args], view_rc, out, "boom")
        return subprocess.CompletedProcess(["gh", *args], 0, "[]", "")

    cmds.gh_read = gh_read
    cmds.views = views  # type: ignore[attr-defined]
    return cmds


def test_r7_a_closed_unmerged_first_parent_landing_counts_as_landed(world: World) -> None:
    """Spec 2026-11-26-landing-method R7, gh#1704: a PR the first-parent log names and the
    forge reports CLOSED with no `mergedAt` is counted as landed, dated by its commit."""
    cmds = _closed_landing_world(world)
    release.waiting_prs(world.clone, cmds)
    (facts,) = world.decided
    (pr,) = facts["prs"]
    when = _git(world.clone, "log", "-1", "--format=%cI").strip()
    assert pr["number"] == 1704 and pr["mergedAt"] == when
    assert "state" not in pr and pr["labels"] == [{"name": "gate:tester"}]


@pytest.mark.parametrize(
    ("kw", "reason"),
    [
        ({"state": "OPEN"}, "state OPEN"),
        ({"state": "MERGED", "merged_at": "2026-11-25T10:00:00Z"}, "state MERGED"),
        ({"state": "CLOSED", "merged_at": "2026-11-25T10:00:00Z"}, "state CLOSED but mergedAt set"),
        ({"raw": "not json"}, "gh pr view did not return JSON"),
        ({"view_rc": 1}, "gh pr view failed: boom"),
    ],
)
def test_r7_a_pr_the_log_names_and_the_view_does_not_confirm_is_missing_with_its_reason(
    world: World, kw: dict[str, Any], reason: str
) -> None:
    cmds = _closed_landing_world(world, **kw)
    with pytest.raises(release.GateStateUnknownError, match="#1704") as err:
        release.waiting_prs(world.clone, cmds)
    assert str(err.value).startswith("the merged-PR read misses #1704 (")
    assert reason in str(err.value)


def test_r7_logged_pr_dates_names_the_newest_commit_of_a_number_named_twice(
    world: World,
) -> None:
    world.land("a.txt", "a\n", "chore: x (#1704)")
    world.land("b.txt", "b\n", "chore: y (#1704)")
    _git(world.clone, "pull", "-q", "--ff-only", "origin", "main")
    tag = release.last_final(world.clone)
    assert tag is not None
    dates = release.logged_pr_dates(world.clone, tag)
    assert set(dates) == {1704}
    assert dates[1704] == _git(world.clone, "log", "-1", "--format=%cI").strip()
    assert release.logged_prs(world.clone, tag) == {1704}


def test_p7_r3_bump_and_lock_check_run_with_no_forge_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("GH_TOKEN", "GITHUB_TOKEN", "FR_RELEASE_STATUS_TOKEN"):
        monkeypatch.setenv(var, "secret")
    envs: list[object] = []

    def fake(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        envs.append(kw.get("env"))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(release.subprocess, "run", fake)
    release._run_bump(tmp_path, "4.24.0")
    release._run_lock_check(tmp_path)
    assert len(envs) == 2
    for env in envs:
        assert isinstance(env, dict) and "secret" not in env.values()


def test_the_default_decide_runs_fr_credential_free_from_the_facts_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"):
        monkeypatch.setenv(var, "secret")
    monkeypatch.setenv("FR_RELEASE_STATUS_TOKEN", "secret")
    facts = tmp_path / "facts.json"
    facts.write_text("{}")
    calls: list[tuple[list[str], object]] = []

    def run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, kw.get("env")))
        doc = {"schema": 1, "repo": "o/r", "last_final": "v1.0.0", "since": None, "waiting": WAITS}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(doc), "")

    assert release._run_release_decide(tmp_path, facts, run=run) == WAITS
    ((cmd, env),) = calls
    assert cmd[-5:] == ["release", "status", "--from-json", str(facts), "--json"]
    assert isinstance(env, dict)
    assert "secret" not in env.values()
    assert "GH_CONFIG_DIR" in env  # an empty gh config: no stored login either


@pytest.mark.parametrize(
    ("rc", "out"),
    [(1, ""), (0, "not json"), (0, json.dumps({"schema": 1})), (0, json.dumps({"schema": 2}))],
)
def test_the_default_decide_fails_closed(tmp_path: Path, rc: int, out: str) -> None:
    def run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, rc, out, "boom")

    with pytest.raises(release.ReleaseError):
        release._run_release_decide(tmp_path, tmp_path / "f.json", run=run)


def test_plain_git_commands_carry_no_forge_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_TOKEN", "secret")
    envs: list[object] = []

    def fake(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        envs.append(kw.get("env"))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(release.subprocess, "run", fake)
    release._git(tmp_path, "tag", "--list")
    release.push(tmp_path)
    plain, pushed = envs
    assert isinstance(plain, dict) and "GH_TOKEN" not in plain
    assert pushed is None  # the push alone authenticates, through gh's helper


def test_the_merged_pr_read_uses_the_workflow_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GH_TOKEN", "app-token")
    monkeypatch.setenv("FR_RELEASE_STATUS_TOKEN", "workflow-token")
    envs: list[object] = []

    def fake(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        envs.append(kw.get("env"))
        return subprocess.CompletedProcess(cmd, 0, "[]", "")

    monkeypatch.setattr(release.subprocess, "run", fake)
    release._run_gh_read(["pr", "list"])
    (env,) = envs
    assert isinstance(env, dict) and env["GH_TOKEN"] == "workflow-token"


def test_the_default_test_command_accepts_the_pep440_spelling_of_an_rc(tmp_path: Path) -> None:
    assert release._run_staged_tests(tmp_path, "5.0.0-rc.1", run=_FakeRun("5.0.0rc1")) is None
    assert release._run_staged_tests(tmp_path, "5.0.0", run=_FakeRun("5.0.0rc1")) is not None


# -- the release as a job graph: prepare / materialise / test-shard / publish ------
# (spec 2026-11-01-ci-speed §3.D, R8-R11). Each job runs in its own fresh checkout,
# so these cases hand the plan and the bundle between separate clones of origin.


def _fresh(world: World, name: str, at: str) -> Path:
    """A new clone of origin, detached at `at`: a job's checkout of the plan's base."""
    path = world.origin.parent / name
    _git(world.origin.parent, "clone", "-q", str(world.origin), str(path))
    _git(path, "checkout", "-q", "--detach", at)
    return path


def _prepare(world: World, *extra: str) -> tuple[Path, dict[str, object]]:
    out = world.origin.parent / "release-out"
    assert world.run("prepare", "--out", str(out), *extra) == 0
    return out, json.loads((out / release.PLAN_FILE).read_text())


def _job(world: World, repo: Path, *argv: str) -> int:
    return release.main(list(argv), repo=repo, commands=world.commands())


def test_prepare_writes_the_plan_and_a_bundle_and_pushes_nothing(world: World) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    base = _tip(world)
    gh_out = world.origin.parent / "gh-output"

    out, plan = _prepare(world, "--github-output", str(gh_out))

    staged = _git(world.clone, "rev-parse", "HEAD").strip()
    assert plan == {
        "version": "4.24.0",
        "rc": False,
        "override": None,
        "base_sha": base,
        "staged_sha": staged,
        "fragments": [".changes/feat-b.yaml"],
    }
    assert _tip(world) == base  # prepare never pushes
    assert world.test_calls == []  # the suite is the test jobs', not prepare's
    assert _gh_writes(world) == []
    lines = gh_out.read_text().splitlines()
    assert "cut=true" in lines and f"base_sha={base}" in lines
    # The bundle, fetched into a fresh clone at base, yields exactly the staged commit.
    fresh = _fresh(world, "fresh", base)
    _git(fresh, "fetch", "-q", str(out / release.BUNDLE_FILE), "refs/heads/main")
    assert _git(fresh, "rev-parse", "FETCH_HEAD").strip() == staged


def test_prepare_with_nothing_to_release_writes_no_plan_and_reports_no_cut(world: World) -> None:
    gh_out = world.origin.parent / "gh-output"
    out = world.origin.parent / "release-out"
    assert world.run("prepare", "--out", str(out), "--github-output", str(gh_out)) == 0
    assert not (out / release.PLAN_FILE).exists()
    assert "cut=false" in gh_out.read_text().splitlines()
    assert _gh_writes(world) == []


def test_prepare_tags_an_untagged_rc_at_head_and_reports_no_cut(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0
    _git(world.origin, "tag", "-d", "v4.24.0-rc.1")  # the tag push failed
    head = world.origin_log("%H")
    world.gh_calls.clear()
    gh_out = world.origin.parent / "gh-output"
    out = world.origin.parent / "release-out"

    assert world.run("prepare", "--out", str(out), "--github-output", str(gh_out)) == 0

    assert not (out / release.PLAN_FILE).exists()
    assert "cut=false" in gh_out.read_text().splitlines()
    assert world.origin_log("%H") == head
    assert "v4.24.0-rc.1" in world.origin_tags()
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0-rc.1"


def test_prepare_records_an_override(world: World) -> None:
    _out, plan = _prepare(world, "--version", "4.30.0")
    assert plan["override"] == "4.30.0" and plan["version"] == "4.30.0"


def test_materialise_checks_out_the_staged_commit_and_pins_origin_main_to_base(
    world: World,
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    world.land("docs/late.md", "late\n")  # main moves on while the jobs run
    job = _fresh(world, "job", str(plan["base_sha"]))
    assert _git(job, "rev-parse", "refs/remotes/origin/main").strip() == _tip(world)

    code = _job(
        world,
        job,
        "materialise",
        "--plan",
        str(out / release.PLAN_FILE),
        "--bundle",
        str(out / release.BUNDLE_FILE),
        "--pin-base",
    )

    assert code == 0
    assert _git(job, "rev-parse", "HEAD").strip() == plan["staged_sha"]
    # Tests that read origin/main judge the base the release pushes onto.
    assert _git(job, "rev-parse", "refs/remotes/origin/main").strip() == plan["base_sha"]


def test_materialise_refuses_a_bundle_whose_head_is_not_the_planned_commit(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    forged = dict(plan, staged_sha=plan["base_sha"])
    (out / release.PLAN_FILE).write_text(json.dumps(forged))
    job = _fresh(world, "job", str(plan["base_sha"]))

    code = _job(
        world,
        job,
        "materialise",
        "--plan",
        str(out / release.PLAN_FILE),
        "--bundle",
        str(out / release.BUNDLE_FILE),
    )

    assert code == release.EXIT_REFUSED
    err = capsys.readouterr().err
    assert "materialise" in err and str(plan["staged_sha"]) in err
    assert _git(job, "rev-parse", "HEAD").strip() == plan["base_sha"]


def test_test_shard_probes_the_version_before_pytest_and_refuses_a_wrong_number(
    tmp_path: Path,
) -> None:
    run = _FakeRun("4.40.1")
    plan = tmp_path / "durations-plan.json"
    plan.write_text("{}")

    failure = release._run_shard_tests(
        tmp_path, "5.0.0", group=2, splits=6, durations=plan, out=tmp_path / "s.json", run=run
    )

    assert failure is not None and "4.40.1" in failure and "5.0.0" in failure
    assert not any("pytest" in c for c in run.calls)


def test_test_shard_runs_its_split_credential_free_with_the_durations_options(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("GH_TOKEN", "GITHUB_TOKEN", "FR_RELEASE_STATUS_TOKEN"):
        monkeypatch.setenv(var, "secret")
    run = _FakeRun("5.0.0")
    plan = tmp_path / "durations-plan.json"
    plan.write_text('{"tests/a.py::t": 1.0}')
    shard = tmp_path / "shard-durations.json"

    assert (
        release._run_shard_tests(
            tmp_path, "5.0.0", group=3, splits=6, durations=plan, out=shard, run=run
        )
        is None
    )

    assert "pytest" not in run.calls[0]  # the probe first
    argv = run.calls[1]
    assert argv[:4] == ["uv", "run", "--locked", "pytest"]
    assert _arg(argv, "--splits") == "6" and _arg(argv, "--group") == "3"
    assert _arg(argv, "--splitting-algorithm") == "least_duration"
    # One `=` token each: a separate path value reads as a test path to pytest's
    # early rootdir scan (tests/integration/test_release_shard_ids.py).
    assert f"--durations-path={shard}" in argv and "--durations-path" not in argv
    assert f"--rootdir={tmp_path}" in argv
    assert _arg(argv, "-n") == "auto"
    for flag in ("--no-cov", "--store-durations", "--clean-durations"):
        assert flag in argv
    # Same options as the collect job, or split-check compares different sets.
    assert _arg(argv, "-o") == release.SHARD_ADDOPTS
    # Every shard splits by the plan's one file; its own run writes the copy.
    assert shard.read_text() == plan.read_text()
    for env in run.envs:
        assert isinstance(env, dict)
        assert not {"GH_TOKEN", "GITHUB_TOKEN", "FR_RELEASE_STATUS_TOKEN"} & set(env)


def test_collect_lists_the_suite_with_the_shards_options_credential_free(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_TOKEN", "secret")
    run = _FakeRun("5.0.0", tail="tests/a.py::t")
    out = tmp_path / "collected.txt"

    assert release._run_collect(tmp_path, out, run=run) is None

    (argv,) = run.calls
    assert argv[:4] == ["uv", "run", "--locked", "pytest"]
    assert "--collect-only" in argv
    assert _arg(argv, "-o") == release.SHARD_ADDOPTS
    assert f"--rootdir={tmp_path}" in argv
    assert "tests/a.py::t" in out.read_text()
    (env,) = run.envs
    assert isinstance(env, dict) and "GH_TOKEN" not in env


def _publish(world: World, out: Path, plan: dict[str, object]) -> int:
    job = _fresh(world, "publisher", str(plan["base_sha"]))
    return _job(
        world,
        job,
        "publish",
        "--plan",
        str(out / release.PLAN_FILE),
        "--bundle",
        str(out / release.BUNDLE_FILE),
    )


def test_publish_pushes_the_staged_commit_then_tags_and_releases_it(world: World) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)

    assert _publish(world, out, plan) == 0

    assert _tip(world) == plan["staged_sha"]
    assert world.origin_version() == "4.24.0"
    assert "v4.24.0" in world.origin_tags()
    (call,) = _release_calls(world)
    assert "add the feature" in _arg(call, "--notes")


def test_publish_when_main_moved_is_superseded_and_exits_zero(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    world.land("docs/late.md", "late\n")
    tip = _tip(world)

    assert _publish(world, out, plan) == 0

    assert _tip(world) == tip
    assert world.origin_tags() == [f"v{BASE}"]
    assert _gh_writes(world) == []
    assert f"superseded: main moved to {tip}" in capsys.readouterr().out


def test_publish_superseded_with_an_override_exits_non_zero(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    out, plan = _prepare(world, "--version", "4.30.0")
    world.land("docs/late.md", "late\n")

    assert _publish(world, out, plan) == release.EXIT_SUPERSEDED

    err = capsys.readouterr().err
    assert "publish: superseded" in err
    assert "re-dispatch: gh workflow run release.yml -f version=4.30.0" in err


def test_publish_still_raises_a_protection_refusal(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    hook = world.origin / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'error: GH013: Repository rule violations' >&2\nexit 1\n")
    hook.chmod(0o755)

    assert _publish(world, out, plan) == release.EXIT_REFUSED

    err = capsys.readouterr().err
    assert "bypass actor" in err and "superseded" not in err
    assert _gh_writes(world) == []


def _racing_push(world: World, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The real `push`, but main moves after publish's base check and before the push."""
    real = release.push
    replies: list[str] = []

    def push(repo: Path) -> str:
        world.land("docs/racer.md", "racer\n", "landed between the check and the push")
        replies.append(real(repo))
        return replies[-1]

    monkeypatch.setattr(release, "push", push)
    return replies


def test_p3_r2_a_real_non_fast_forward_at_the_push_is_superseded(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    replies = _racing_push(world, monkeypatch)

    assert _publish(world, out, plan) == 0

    assert replies == ["race"]  # git itself refused the non-fast-forward
    tip = _tip(world)
    assert tip != plan["staged_sha"]
    assert world.origin_tags() == [f"v{BASE}"]
    assert _gh_writes(world) == []
    assert f"superseded: main moved to {tip}" in capsys.readouterr().out


def test_p3_r2_a_real_non_fast_forward_with_an_override_names_the_redispatch(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out, plan = _prepare(world, "--version", "4.30.0")
    replies = _racing_push(world, monkeypatch)

    assert _publish(world, out, plan) == release.EXIT_SUPERSEDED

    assert replies == ["race"]
    assert _gh_writes(world) == []
    assert "re-dispatch: gh workflow run release.yml -f version=4.30.0" in capsys.readouterr().err


def test_p3_r1_a_rerun_after_a_landed_push_skips_the_push_and_finishes(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    # The first publish pushed the release commit, then `finish` failed (no tag).
    _git(world.clone, "push", "-q", "origin", f"{plan['staged_sha']}:refs/heads/main")
    assert world.origin_tags() == [f"v{BASE}"]
    pushes: list[Path] = []
    monkeypatch.setattr(release, "push", lambda repo: pushes.append(repo) or "ok")

    assert _publish(world, out, plan) == 0

    assert pushes == []  # already on main: nothing to push
    assert _tip(world) == plan["staged_sha"]
    assert "v4.24.0" in world.origin_tags()
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0"
    assert "superseded" not in capsys.readouterr().out


# -- p3-r3 / p3-r4: collect and test-shard read the plan, through the seam ---------


def _materialised(world: World, out: Path, plan: dict[str, object], name: str = "job") -> Path:
    job = _fresh(world, name, str(plan["base_sha"]))
    code = _job(
        world,
        job,
        "materialise",
        "--plan",
        str(out / release.PLAN_FILE),
        "--bundle",
        str(out / release.BUNDLE_FILE),
        "--pin-base",
    )
    assert code == 0
    return job


def _shard_argv(out: Path, tmp: Path) -> list[str]:
    durations = tmp / "durations-plan.json"
    durations.write_text("{}")
    return [
        "test-shard",
        "--plan",
        str(out / release.PLAN_FILE),
        "--group",
        "2",
        "--splits",
        "6",
        "--durations",
        str(durations),
        "--out",
        str(tmp / "shard.json"),
    ]


def _recording(
    world: World, failure: str | None = None
) -> tuple[release.Commands, list[tuple[str, object]]]:
    calls: list[tuple[str, object]] = []
    cmds = world.commands()

    def shard(repo: Path, new: str, **kw: object) -> str | None:
        calls.append(("shard", (repo, new, kw)))
        return failure

    def collect(repo: Path, out: Path) -> str | None:
        calls.append(("collect", (repo, out)))
        return failure

    cmds.shard = shard
    cmds.collect = collect
    return cmds, calls


def test_p3_r4_test_shard_hands_the_plans_version_to_the_shard_seam(world: World) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    job = _materialised(world, out, plan)
    cmds, calls = _recording(world)
    argv = _shard_argv(out, world.origin.parent)

    assert release.main(argv, repo=job, commands=cmds) == 0

    ((what, (repo, new, kw)),) = calls
    assert what == "shard" and repo == job and new == "4.24.0"
    assert kw["group"] == 2 and kw["splits"] == 6
    assert kw["durations"] == Path(argv[argv.index("--durations") + 1])
    assert kw["out"] == Path(argv[argv.index("--out") + 1])


def test_p3_r4_a_red_shard_refuses_naming_the_shard_and_version(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    job = _materialised(world, out, plan)
    cmds, _calls = _recording(world, failure="1 failed, 3515 passed")

    assert release.main(_shard_argv(out, world.origin.parent), repo=job, commands=cmds) == (
        release.EXIT_REFUSED
    )

    err = capsys.readouterr().err
    assert "test-shard: shard 2/6 is red at 4.24.0" in err
    assert "1 failed, 3515 passed" in err


def test_p3_r4_collect_writes_through_the_seam_and_refuses_a_failed_collection(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    job = _materialised(world, out, plan)
    collected = world.origin.parent / "collected.txt"
    argv = ["collect", "--plan", str(out / release.PLAN_FILE), "--out", str(collected)]

    cmds, calls = _recording(world)
    assert release.main(argv, repo=job, commands=cmds) == 0
    assert calls == [("collect", (job, collected))]

    cmds, _ = _recording(world, failure="ImportError: boom")
    assert release.main(argv, repo=job, commands=cmds) == release.EXIT_REFUSED
    err = capsys.readouterr().err
    assert "collect: collection failed" in err and "ImportError: boom" in err


@pytest.mark.parametrize("cmd", ["collect", "test-shard"])
def test_p3_r3_a_suite_job_refuses_a_head_that_is_not_the_staged_commit(
    world: World, capsys: pytest.CaptureFixture[str], cmd: str
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    job = _fresh(world, "unmaterialised", str(plan["base_sha"]))  # never materialised
    cmds, calls = _recording(world)
    tmp = world.origin.parent
    argv = (
        _shard_argv(out, tmp)
        if cmd == "test-shard"
        else ["collect", "--plan", str(out / release.PLAN_FILE), "--out", str(tmp / "c.txt")]
    )

    assert release.main(argv, repo=job, commands=cmds) == release.EXIT_REFUSED

    assert calls == []
    err = capsys.readouterr().err
    assert f"{cmd}: " in err and str(plan["staged_sha"]) in err


@pytest.mark.parametrize("cmd", ["collect", "test-shard"])
def test_p3_r3_a_suite_job_refuses_an_origin_main_not_pinned_to_the_base(
    world: World, capsys: pytest.CaptureFixture[str], cmd: str
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    job = _materialised(world, out, plan)
    world.land("docs/late.md", "late\n")
    _git(job, "fetch", "-q", "origin")  # origin/main is no longer the pinned base
    cmds, calls = _recording(world)
    tmp = world.origin.parent
    argv = (
        _shard_argv(out, tmp)
        if cmd == "test-shard"
        else ["collect", "--plan", str(out / release.PLAN_FILE), "--out", str(tmp / "c.txt")]
    )

    assert release.main(argv, repo=job, commands=cmds) == release.EXIT_REFUSED

    assert calls == []
    err = capsys.readouterr().err
    assert "origin/main" in err and str(plan["base_sha"]) in err


def test_p3_r3_collect_requires_the_plan(tmp_path: Path) -> None:
    cmds = release.Commands(collect=lambda repo, out: pytest.fail("collect ran"))
    with pytest.raises(SystemExit) as exc:
        release.main(["collect", "--out", str(tmp_path / "c.txt")], repo=tmp_path, commands=cmds)
    assert exc.value.code == 2
    assert not (tmp_path / "c.txt").exists()


# -- p3-r5: flags a subcommand would ignore are refused ------------------------------


@pytest.mark.parametrize(
    "argv",
    [
        ["--dry-run", "prepare", "--out", "o"],
        ["--dry-run", "publish", "--plan", "p", "--bundle", "b"],
        ["--version", "9.0.0", "publish", "--plan", "p", "--bundle", "b"],
        ["--version", "9.0.0", "materialise", "--plan", "p", "--bundle", "b"],
        ["--version", "9.0.0", "collect", "--plan", "p", "--out", "o"],
        [
            "--version",
            "9.0.0",
            "test-shard",
            "--plan",
            "p",
            "--group",
            "1",
            "--splits",
            "6",
            "--durations",
            "d",
            "--out",
            "o",
        ],
    ],
    ids=["dry-prepare", "dry-publish", "v-publish", "v-materialise", "v-collect", "v-shard"],
)
def test_p3_r5_a_flag_the_subcommand_would_ignore_is_refused(
    argv: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc:
        release.main(argv, repo=tmp_path)
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert ("--dry-run" if "--dry-run" in argv else "--version") in err


def test_p3_r5_the_top_level_version_still_reaches_prepare(world: World) -> None:
    out = world.origin.parent / "release-out"
    assert world.run("--version", "4.30.0", "prepare", "--out", str(out)) == 0
    assert json.loads((out / release.PLAN_FILE).read_text())["override"] == "4.30.0"


# -- p3-r6: RC, floor and gate-unknown through prepare -> publish ---------------------


def test_p3_r6_a_job_graph_rc_is_published_as_a_prerelease(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    out, plan = _prepare(world)
    assert plan["rc"] is True and plan["version"] == "4.24.0-rc.1"
    assert plan["fragments"] == []

    assert _publish(world, out, plan) == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.1"
    assert world.origin_show(".changes/feat-b.yaml") is not None  # not consumed
    assert "v4.24.0-rc.1" in world.origin_tags()
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0-rc.1" and "--prerelease" in call


def test_p3_r6_a_job_graph_floor_mismatch_files_an_issue_and_exits_floor(world: World) -> None:
    world.land(
        "packages/demo/src/demo/new.py", 'SCOPE_FR_VERSION = ">=4.24.0,<5.0.0"\n', "floor PR"
    )
    world.fragment("feat-b", "minor", "the floor's feature")
    world.fragment("big", "major", "a breaking change")
    out, plan = _prepare(world)
    assert plan["version"] == "5.0.0"

    assert _publish(world, out, plan) == release.EXIT_FLOOR

    assert "v5.0.0" in world.origin_tags()
    assert len(_release_calls(world)) == 1
    (issue,) = _issue_calls(world)
    assert "packages/demo/src/demo/new.py" in _arg(issue, "--body")


def test_p3_r6_a_gate_state_unknown_makes_prepare_plan_an_rc(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    cmds = world.commands()
    cmds.gh_read = lambda args: subprocess.CompletedProcess(args, 1, "", "HTTP 502")
    out = world.origin.parent / "release-out"

    assert release.main(["prepare", "--out", str(out)], repo=world.clone, commands=cmds) == 0

    plan = json.loads((out / release.PLAN_FILE).read_text())
    assert plan["rc"] is True and plan["version"] == "4.24.0-rc.1"
    assert plan["fragments"] == []
    assert world.origin_tags() == [f"v{BASE}"]  # prepare pushes and tags nothing


def test_the_recompute_loop_is_gone() -> None:
    assert not hasattr(release, "MAX_ATTEMPTS")
    assert not hasattr(release, "EXIT_RACE")


# -- no RC when nothing installable changed (spec 2026-11-08-sweep-fixes R16-R18) ---


def _noop_line(tag: str) -> str:
    return f"nothing installable changed since {tag}: no release"


def _released_nothing(world: World, head: list[str], tags: list[str], tested: int) -> None:
    assert world.origin_log("%H") == head
    assert world.origin_tags() == tags
    assert len(world.test_calls) == tested
    assert _release_calls(world) == []


def _rc_cut(world: World) -> None:
    """A waiting PR's code and fragment land and cut v4.24.0-rc.1."""
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    assert world.run() == 0
    assert world.origin_log()[0] == "release: v4.24.0-rc.1"
    world.gh_calls.clear()


def _fail_the_read(world: World) -> release.Commands:
    cmds = world.commands()
    cmds.gh_read = lambda args: subprocess.CompletedProcess(args, 1, "", "HTTP 502")
    return cmds


def _pull(world: World) -> None:
    _git(world.clone, "pull", "-q", "--ff-only", "origin", "main")


@pytest.mark.parametrize(
    "rel",
    [
        "docs/archive.md",
        "tests/unit/test_new.py",
        ".github/workflows/x.yml",
        ".changes/README.md",
        "AGENTS.md",
        ".test_durations",
    ],
)
def test_r16_a_housekeeping_merge_after_an_rc_cuts_nothing_and_says_so(
    world: World, capsys: pytest.CaptureFixture[str], rel: str
) -> None:
    _rc_cut(world)
    world.land(rel, "housekeeping\n")
    head, tags, tested = world.origin_log("%H"), world.origin_tags(), len(world.test_calls)
    capsys.readouterr()

    assert world.run() == 0

    _released_nothing(world, head, tags, tested)
    assert _noop_line("v4.24.0-rc.1") in capsys.readouterr().out.splitlines()


def test_r16_a_docs_merge_with_no_rc_above_the_final_compares_with_the_final(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    world.land("docs/archive.md", "housekeeping\n")
    world.waiting = list(WAITS)
    head = world.origin_log("%H")

    assert world.run() == 0

    _released_nothing(world, head, [f"v{BASE}"], 0)
    assert world.bump_calls == []
    assert _noop_line(f"v{BASE}") in capsys.readouterr().out.splitlines()


def test_r16_a_fragment_only_merge_with_no_rc_above_the_final_cuts_nothing(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    head = world.origin_log("%H")

    assert world.run() == 0

    _released_nothing(world, head, [f"v{BASE}"], 0)
    assert _noop_line(f"v{BASE}") in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize("bump", ["patch", "minor", "major"])
def test_r16_a_fragment_only_merge_after_an_rc_cuts_nothing_even_a_major(
    world: World, capsys: pytest.CaptureFixture[str], bump: str
) -> None:
    _rc_cut(world)
    world.fragment("later", bump, "a later change")
    head, tags, tested = world.origin_log("%H"), world.origin_tags(), len(world.test_calls)
    capsys.readouterr()

    assert world.run() == 0

    _released_nothing(world, head, tags, tested)
    assert _noop_line("v4.24.0-rc.1") in capsys.readouterr().out.splitlines()


def test_r16_an_unknown_gate_state_with_nothing_installable_takes_the_same_no_op(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("feat-b", "minor", "add the feature")
    head = world.origin_log("%H")

    assert release.main([], repo=world.clone, commands=_fail_the_read(world)) == 0

    _released_nothing(world, head, [f"v{BASE}"], 0)
    out = capsys.readouterr().out
    assert _noop_line(f"v{BASE}") in out.splitlines()
    assert "HTTP 502" in out  # why it could not promote is still on the record


def test_r16_an_unknown_gate_state_after_an_rc_takes_the_same_no_op(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _rc_cut(world)
    world.land("docs/archive.md", "housekeeping\n")
    head, tags, tested = world.origin_log("%H"), world.origin_tags(), len(world.test_calls)
    capsys.readouterr()

    assert release.main([], repo=world.clone, commands=_fail_the_read(world)) == 0

    _released_nothing(world, head, tags, tested)
    assert _noop_line("v4.24.0-rc.1") in capsys.readouterr().out.splitlines()


def test_r16_an_unknown_gate_state_with_a_code_merge_still_cuts_an_rc(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")

    assert release.main([], repo=world.clone, commands=_fail_the_read(world)) == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.1"


def test_r16_a_code_merge_beside_housekeeping_cuts_the_next_rc(world: World) -> None:
    _rc_cut(world)
    world.land("docs/archive.md", "housekeeping\n")
    world.land("packages/demo/src/demo/later.py", "LATER = 1\n")

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.2"
    assert "v4.24.0-rc.2" in world.origin_tags()


@pytest.mark.parametrize(
    "rel",
    [
        "plugins/super-fr/hooks/x.sh",
        "scripts/install.sh",
        "uv-extra.lock",
        "a-brand-new-top-level-file",
        "plugins/README.md",
    ],
)
def test_r16_any_path_outside_the_denylist_cuts_the_rc(world: World, rel: str) -> None:
    _rc_cut(world)
    world.land(rel, "changed\n")

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.2"


def test_r16_a_move_out_of_plugins_into_docs_cuts_the_rc(world: World) -> None:
    world.land("plugins/super-fr/hooks/guard.md", "a line of a real file\n" * 20)
    _rc_cut(world)
    _git(world.other, "pull", "-q", "--ff-only", "origin", "main")
    _git(world.other, "mv", "plugins/super-fr/hooks/guard.md", "docs/guard.md")
    _git(world.other, "commit", "-q", "-m", "move it out")
    _git(world.other, "push", "-q", "origin", "HEAD:main")

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.2"


def test_r16_with_no_tag_to_compare_against_an_rc_is_cut_as_today(world: World) -> None:
    _git(world.origin, "tag", "-d", f"v{BASE}")
    world.fragment("feat-b", "minor", "add the feature")  # fragment-only: nothing to compare
    world.waiting = list(WAITS)

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0-rc.1"
    assert "v4.24.0-rc.1" in world.origin_tags()


def test_r16_a_failing_git_diff_refuses_and_never_reads_as_nothing_changed(
    world: World, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    head = world.origin_log("%H")
    ghost = release.Version.parse("4.24.0-rc.1")  # listed, but no such ref: git really fails
    monkeypatch.setattr(
        release, "_rcs_above", lambda repo, base, merged=False: [(ghost, ghost.tag)]
    )

    assert world.run() == release.EXIT_REFUSED

    _released_nothing(world, head, [f"v{BASE}"], 0)
    captured = capsys.readouterr()
    assert ghost.tag in captured.err
    assert "no release" not in captured.out


def test_r16_the_diff_runs_credential_free(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.waiting = list(WAITS)
    _pull(world)  # a dry run reads the clone as it is
    monkeypatch.setenv("GH_TOKEN", "secret")
    envs: list[object] = []
    real = subprocess.run

    def spy(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        if "--no-renames" in cmd and "-z" in cmd:
            envs.append(kw.get("env"))
        return real(cmd, **kw)  # type: ignore[call-overload,no-any-return]

    monkeypatch.setattr(subprocess, "run", spy)

    assert world.run("--dry-run") == 0

    (env,) = envs
    assert isinstance(env, dict) and "GH_TOKEN" not in env


def test_r16_dry_run_prints_the_no_op_line(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _rc_cut(world)
    world.land("docs/archive.md", "housekeeping\n")
    _pull(world)
    capsys.readouterr()

    assert world.run("--dry-run") == 0

    out = capsys.readouterr().out
    assert _noop_line("v4.24.0-rc.1") in out.splitlines()
    assert "would cut" not in out
    assert "#9" in out  # what waits stays on the record
    assert "is tagged" in out


def test_r16_prepare_prints_the_no_op_line_and_reports_no_cut(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _rc_cut(world)
    world.land("docs/archive.md", "housekeeping\n")
    head = world.origin_log("%H")
    gh_out = world.origin.parent / "gh-output"
    out = world.origin.parent / "release-out"
    capsys.readouterr()

    assert world.run("prepare", "--out", str(out), "--github-output", str(gh_out)) == 0

    assert _noop_line("v4.24.0-rc.1") in capsys.readouterr().out.splitlines()
    assert "cut=false" in gh_out.read_text().splitlines()
    assert not (out / release.PLAN_FILE).exists()
    assert world.origin_log("%H") == head
    assert _gh_writes(world) == []


def test_r18_gates_passing_with_identical_code_since_the_rc_cut_the_final(world: World) -> None:
    _rc_cut(world)
    world.land("docs/archive.md", "housekeeping\n")
    assert world.run() == 0  # still waiting: nothing
    assert world.origin_log()[0] != "release: v4.24.0"
    world.waiting = []

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0"
    assert "v4.24.0" in world.origin_tags()
    assert world.origin_show(".changes/feat-b.yaml") is None


def test_r18_a_gate_passing_on_an_rc_head_with_no_fragment_left_still_cuts_the_final(
    world: World,
) -> None:
    _rc_cut(world)
    _git(world.other, "pull", "-q", "--ff-only", "origin", "main")
    _git(world.other, "rm", "-q", ".changes/feat-b.yaml")
    _git(world.other, "commit", "-q", "-m", "drop the fragment")
    _git(world.other, "push", "-q", "origin", "HEAD:main")
    world.waiting = []

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.24.0"


def test_r18_a_pending_fragment_with_nothing_waiting_and_nothing_installable_releases(
    world: World,
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    world.land("docs/archive.md", "housekeeping\n")

    assert world.run() == 0

    assert world.origin_log()[0] == "release: v4.23.1"
    assert "v4.23.1" in world.origin_tags()
    assert world.origin_show(".changes/fix-a.yaml") is None


def test_r18_version_releases_while_something_waits_and_nothing_installable_changed(
    world: World,
) -> None:
    world.land("docs/archive.md", "housekeeping\n")
    world.waiting = list(WAITS)

    assert world.run("--version", "4.30.0") == 0

    assert world.origin_log()[0] == "release: v4.30.0"
    assert "v4.30.0" in world.origin_tags()
    assert world.status_calls == 0


def test_r18_an_untagged_rc_at_head_is_tagged_with_a_docs_merge_above_it(world: World) -> None:
    _rc_cut(world)
    _git(world.origin, "tag", "-d", "v4.24.0-rc.1")  # the tag push failed
    world.land("docs/archive.md", "housekeeping\n")
    head = world.origin_log("%H")

    assert world.run() == 0

    assert world.origin_log("%H") == head
    assert "v4.24.0-rc.1" in world.origin_tags()
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0-rc.1" and "--prerelease" in call


def test_r18_a_second_untagged_rc_is_tagged_with_an_older_rc_tag_below_it(world: World) -> None:
    _rc_cut(world)
    world.land("packages/demo/src/demo/later.py", "LATER = 1\n")
    assert world.run() == 0
    assert world.origin_log()[0] == "release: v4.24.0-rc.2"
    _git(world.origin, "tag", "-d", "v4.24.0-rc.2")
    head = world.origin_log("%H")
    world.gh_calls.clear()

    assert world.run() == 0

    assert world.origin_log("%H") == head
    assert "v4.24.0-rc.2" in world.origin_tags()


def test_the_old_any_commit_check_is_gone() -> None:
    assert not hasattr(release, "_merged_since")


def test_the_live_artifacts_are_the_fragments_not_the_retired_matrix() -> None:
    """Spec 2026-11-04-repo-feature-settings R19: the matrix kind is retired."""
    assert release.LIVE_ARTIFACT_RE.match(FRAGMENT)
    assert not release.LIVE_ARTIFACT_RE.match("docs/acceptance/matrix.yaml")
    assert not release.LIVE_ARTIFACT_RE.match("docs/acceptance/features/sub/x.yaml")


# -- the merge queue's hold (spec 2026-11-19-wave-merge-queue R17-R19, §G) -------------------


def test_with_no_hold_fr_is_never_asked_about_one(world: World) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    assert world.run() == 0
    assert world.hold_facts == []  # no ref, no verdict to ask for


def test_an_open_hold_cuts_nothing_and_release_py_passes_it_in_the_facts(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    sha = world.hold("open")
    before = world.origin_log("%H")
    assert world.run() == 0
    assert world.origin_log("%H") == before and world.origin_tags() == [f"v{BASE}"]
    assert world.bump_calls == [] and _gh_writes(world) == []
    (facts,) = world.hold_facts
    hold = facts["hold"]
    assert isinstance(hold, dict)
    assert (hold["state"], hold["scope"], hold["wave"], hold["sha"]) == (
        "open", "s-11111111", 3, sha)  # fmt: skip
    assert hold["parent"] == _tip(world) and hold["refreshed"]
    out = capsys.readouterr().out
    assert "held: the merge queue of scope s-11111111 (wave 3)" in out
    assert world.origin_hold() == (sha, world.origin_hold()[1])  # type: ignore[index]  # untouched


def test_an_open_hold_holds_an_rc_too(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.merged = [
        {"number": 9, "title": "t", "url": "u", "mergedAt": "2030-01-01T00:00:00Z",
         "headRefName": "feat/x", "labels": [{"name": "gate:tester"}]},
    ]  # fmt: skip
    world.waiting = list(WAITS)
    world.hold("open")
    assert world.run() == 0
    assert world.bump_calls == [] and world.origin_tags() == [f"v{BASE}"]
    assert world.read_calls == []  # held before the forge is read


def test_a_version_run_is_held_too_and_prints_how_to_clear_the_hold(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.hold("open")
    assert world.run("--version", "4.30.0") == release.EXIT_REFUSED
    assert world.bump_calls == []
    err = capsys.readouterr().err
    assert "git push origin --delete fr-hold/queue" in err
    assert "gh workflow run release.yml -f version=4.30.0" in err


def test_an_open_hold_older_than_a_day_is_ignored_with_a_warning(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    world.hold("open", ago=timedelta(hours=25))
    assert world.run() == 0
    assert world.bump_calls == ["4.23.1"] and "v4.23.1" in world.origin_tags()
    out = capsys.readouterr().out
    assert "warning:" in out and "s-11111111" in out and "24 hours" in out


def test_a_cleared_hold_and_no_hold_never_hold(world: World) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    world.hold("cleared")
    assert world.run() == 0
    assert world.bump_calls == ["4.23.1"]


def test_a_ref_that_is_no_hold_message_holds_until_cleared(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    world.hold("open", message="somebody's branch")
    assert world.run() == 0
    assert world.bump_calls == []
    assert "scope unreadable" in capsys.readouterr().out


def _cleared(world: World) -> bool:
    held = world.origin_hold()
    assert held is not None
    return held[1].startswith("fr-hold: cleared scope s-11111111 wave 3 opened ")


def test_a_finished_release_clears_a_drained_hold_its_base_contains(world: World) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    drained = world.hold("drained")  # parent: the main this run's base contains
    assert world.run() == 0
    assert world.bump_calls == ["4.23.1"] and "v4.23.1" in world.origin_tags()
    assert _cleared(world)
    assert world.origin_hold()[0] != drained  # type: ignore[index]  # a new commit, leased


def test_an_rc_counts_as_cut_and_clears_the_hold(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.merged = [
        {"number": 9, "title": "t", "url": "u", "mergedAt": "2030-01-01T00:00:00Z",
         "headRefName": "feat/x", "labels": [{"name": "gate:tester"}]},
    ]  # fmt: skip
    world.waiting = list(WAITS)
    world.hold("drained")
    assert world.run() == 0
    assert any("-rc." in t for t in world.origin_tags())
    assert _cleared(world)


def test_a_run_that_cuts_nothing_clears_too(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.hold("drained")  # no fragment pending, the version already tagged
    assert world.run() == 0
    assert world.bump_calls == [] and _cleared(world)
    assert "cleared the merge queue hold" in capsys.readouterr().out


def test_nothing_installable_since_the_rc_clears_the_hold(world: World) -> None:
    world.change("feat-b", "minor", "add the feature")
    world.merged = [
        {"number": 9, "title": "t", "url": "u", "mergedAt": "2030-01-01T00:00:00Z",
         "headRefName": "feat/x", "labels": [{"name": "gate:tester"}]},
    ]  # fmt: skip
    world.waiting = list(WAITS)
    assert world.run() == 0  # the RC
    world.land("docs/x.md", "docs only\n")
    world.hold("drained")
    assert world.run() == 0
    assert _cleared(world)


def test_a_drained_hold_the_run_s_base_does_not_contain_is_left_for_the_next_run(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(world.other, "fetch", "-q", "origin")
    side = _git(world.other, "commit-tree", "origin/main^{tree}", "-p", "origin/main",
                "-m", "a drain this run's base never saw").strip()  # fmt: skip
    drained = world.hold("drained", parent=side)
    assert world.run() == 0
    assert world.origin_hold() == (drained, world.origin_hold()[1])  # type: ignore[index]
    assert "left for the run its push starts" in capsys.readouterr().out


def test_a_superseded_run_clears_nothing(world: World) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    drained = world.hold("drained")
    world.before_push = lambda n: world.land("docs/late.md", "late\n")
    assert world.run() == 0
    assert not any(s.startswith("release:") for s in world.origin_log())
    held = world.origin_hold()
    assert held is not None and held[0] == drained  # the run that supersedes it clears


def test_a_failed_run_clears_nothing(world: World) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    drained = world.hold("drained")
    world.test_failure = "1 failed"
    assert world.run() == release.EXIT_REFUSED
    held = world.origin_hold()
    assert held is not None and held[0] == drained


def test_a_hold_unreadable_after_the_release_says_the_release_published(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r13: `clear_hold` does not borrow `fetch_hold`'s "refusing to release"."""

    def unreadable(repo: Path) -> None:
        raise release.HoldReadError("cannot read the merge queue hold: refusing to release", "boom")

    monkeypatch.setattr(release, "fetch_hold", unreadable)
    with pytest.raises(release.ReleaseError) as raised:
        release.clear_hold(world.clone)
    text = str(raised.value)
    assert "release published; could not read the hold to clear it: boom" in text
    assert "clear it" in text and "refusing to release" not in text


def test_the_clear_is_leased_on_the_drained_sha_so_a_newer_queue_is_never_cleared(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    world.hold("drained")
    stale = release.fetch_hold(world.clone)
    newer = world.hold("open")  # a newer queue opened after the run read the drained hold
    monkeypatch.setattr(release, "fetch_hold", lambda repo: stale)
    release.clear_hold(world.clone)
    held = world.origin_hold()
    assert held is not None and held[0] == newer
    assert "not cleared" in capsys.readouterr().out


def test_a_hold_that_cannot_be_read_refuses_rather_than_releasing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    _git(world.clone, "remote", "set-url", "origin", str(world.origin) + ".gone")
    with pytest.raises(release.ReleaseError):
        release.fetch_hold(world.clone)


def test_a_dry_run_reports_the_hold_and_writes_nothing(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    world.hold("open")
    assert world.run("--dry-run") == 0
    assert "held: the merge queue of scope" in capsys.readouterr().out


def test_the_default_hold_decide_asks_fr_for_the_verdict_credential_free(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_TOKEN", "secret")
    calls: list[tuple[list[str], object]] = []

    def run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, kw.get("env")))
        doc = {
            "schema": 1,
            "waiting": [],
            "held": {"scope": "s", "wave": 1, "refreshed": None},
            "warnings": ["w"],
        }
        return subprocess.CompletedProcess(cmd, 0, json.dumps(doc), "")

    verdict = release._run_hold_decide(tmp_path, tmp_path / "f.json", run=run)
    assert verdict == {"held": {"scope": "s", "wave": 1, "refreshed": None}, "warnings": ["w"]}
    ((cmd, env),) = calls
    assert cmd[-5:] == ["release", "status", "--from-json", str(tmp_path / "f.json"), "--json"]
    assert isinstance(env, dict) and "secret" not in env.values()


@pytest.mark.parametrize(
    "rc, out", [(1, ""), (0, "not json"), (0, json.dumps({"schema": 1, "waiting": []}))]
)
def test_the_default_hold_decide_fails_closed(tmp_path: Path, rc: int, out: str) -> None:
    def run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, rc, out, "boom")

    with pytest.raises(release.ReleaseError):
        release._run_hold_decide(tmp_path, tmp_path / "f.json", run=run)


def test_the_prepare_job_with_a_held_hold_reports_no_cut_and_clears_nothing(
    world: World,
) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    sha = world.hold("open")
    out = world.clone.parent / "out"
    gh_out = world.clone.parent / "gh-output"
    assert world.run("prepare", "--out", str(out), "--github-output", str(gh_out)) == 0
    assert gh_out.read_text().strip() == "cut=false"
    held = world.origin_hold()
    assert held is not None and held[0] == sha


def test_the_clearing_commit_is_a_merge_whose_second_parent_is_the_drained_hold(
    world: World,
) -> None:
    """p4-r1: the push that clears is a fast-forward, so a remote that forbids non-fast-forward
    updates takes it; the first parent keeps its meaning, the drained main."""
    world.fragment("fix-a", "patch", "fix the thing")
    main = _tip(world)
    drained = world.hold("drained")
    assert world.run() == 0
    sha, _ = world.origin_hold()  # type: ignore[misc]
    parents = _git(world.origin, "rev-list", "--parents", "-1", sha).split()[1:]
    assert parents == [main, drained]
    _git(world.origin, "merge-base", "--is-ancestor", drained, sha)


def test_a_hold_with_two_parents_reads_its_first_parent(world: World) -> None:
    drained = world.hold("drained")
    _git(world.other, "fetch", "-q", "origin")
    main = _git(world.other, "rev-parse", "origin/main").strip()
    message = _git(world.other, "log", "-1", "--format=%B", drained).strip()
    merge = _git(world.other, "commit-tree", f"{main}^{{tree}}", "-p", main, "-p", drained,
                 "-m", message).strip()  # fmt: skip
    _git(world.other, "push", "-q", "--force", "origin", f"{merge}:refs/heads/fr-hold/queue")
    hold = release.fetch_hold(world.clone)
    assert hold is not None and hold.parent == main and hold.sha == merge


def test_a_run_the_floor_check_fails_clears_nothing(world: World) -> None:
    """p4-r4: EXIT_FLOOR is a failed run; only EXIT_OK clears."""
    world.land(
        "packages/demo/src/demo/new.py", 'SCOPE_FR_VERSION = ">=4.24.0,<5.0.0"\n', "floor PR"
    )
    world.fragment("feat-b", "minor", "the floor's feature")
    world.fragment("big", "major", "a breaking change")
    drained = world.hold("drained")
    assert world.run() == release.EXIT_FLOOR
    held = world.origin_hold()
    assert held is not None and held[0] == drained


def test_publish_rereads_the_hold_and_pushes_nothing_when_one_opened_during_the_suite(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    """p4-r3: prepare read no hold, the suite ran, a queue opened its hold on the staged base:
    publish does not release over it."""
    world.fragment("feat-b", "minor", "add the feature")
    out, plan = _prepare(world)
    sha = world.hold("open")  # opened on the staged base, after prepare read the ref
    tip = _tip(world)
    capsys.readouterr()

    assert _publish(world, out, plan) == 0

    assert _tip(world) == tip and world.origin_tags() == [f"v{BASE}"]
    assert _gh_writes(world) == []
    said = capsys.readouterr().out
    assert "held: the merge queue of scope" in said and "nothing is pushed" in said
    held = world.origin_hold()
    assert held is not None and held[0] == sha  # and it clears nothing


# -- fragments on the `fr` branch (spec 2026-12-09-quiet-cutover R55) -------------------------

QUIET_SWITCH = "schema: 1\nplacement: quiet\nforge:\n  labels: off\n"


def _push_files(world: World, branch: str, files: dict[str, str]) -> str:
    """Set origin's *branch* to hold exactly *files*: a new commit on top of what it held (a
    first commit when it held nothing), never forced; the new tip."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "s"
        have = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/heads/{branch}"],
                              cwd=world.origin, capture_output=True).returncode == 0  # fmt: skip
        if have:
            _git(Path(tmp), "clone", "-q", "-b", branch, str(world.origin), str(scratch))
            _git(scratch, "rm", "-q", "-r", "--ignore-unmatch", ".")
        else:
            scratch.mkdir()
            _git(scratch, "init", "-q", "-b", branch)
        for rel, text in files.items():
            (scratch / rel).parent.mkdir(parents=True, exist_ok=True)
            (scratch / rel).write_text(text)
        _git(scratch, "add", "-A")
        _git(scratch, "commit", "-q", "--allow-empty", "-m", f"state of {branch}")
        _git(scratch, "push", "-q", str(world.origin), branch)
        return _git(scratch, "rev-parse", "HEAD").strip()


def _oid(branch: str) -> str:
    import hashlib

    return hashlib.sha1(branch.encode()).hexdigest()


def _pr(number: int, branch: str, **extra: object) -> dict[str, object]:
    """A merged PR as `gh pr list` reports it: from this repo, at the head `fr push` recorded."""
    return {"number": number, "headRefName": branch, "title": "t", "url": "u",
            "mergedAt": (datetime.now(UTC) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "labels": [], "isCrossRepository": False,
            **extra}  # fmt: skip


def _quiet_world(world: World, fragments: dict[str, tuple[str, str]]) -> str:
    """origin goes quiet: `fr-config` holds the switch, `fr` the feature roots of
    *fragments* (head branch -> (bump, summary)), and each is a merged PR; `fr`'s tip."""
    _push_files(world, "fr-config", {".fr/settings.yaml": QUIET_SWITCH})
    sha = _write_fr(world, fragments)
    world.merged = [_pr(100 + i, branch) for i, branch in enumerate(fragments)]
    return sha


def _write_fr(world: World, fragments: dict[str, tuple[str, str]]) -> str:
    from fr.artifacts.paths import KIND_DIRS

    files = {"README.md": "fr\n"}
    for branch, (bump, summary) in fragments.items():
        fid = release.changes.fragment_id(branch)
        files[f"features/{fid}/{KIND_DIRS['change']}/{fid}.yaml"] = (
            f"schema_version: 1\nbump: {bump}\nsummary: {json.dumps(summary)}\n"
        )
    return _push_files(world, "fr", files)


def test_quiet_the_release_reads_the_fragments_of_the_merged_prs_and_deletes_none(
    world: World,
) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    sha = _quiet_world(world, {"feat/a": ("minor", "adds a"), "fix/b": ("patch", "fixes b")})
    assert world.run() == 0
    assert world.origin_version() == "4.24.0"
    changed = _git(world.origin, "show", "--name-status", "--format=", "main").splitlines()
    assert all(not line.startswith("D") for line in changed), changed
    assert {line.split("\t")[1] for line in changed} <= {
        "pyproject.toml",
        "packages/demo/pyproject.toml",
        "packages/fr-opencode-plugin/package.json",
        "plugins/super-fr/.claude-plugin/plugin.json",
        ".claude-plugin/marketplace.json",
        "uv.lock",
    }
    body = "\n".join(world.origin_log("%b"))
    assert "adds a" in body and "fixes b" in body
    assert f"fr-commit: {sha}" in body
    (call,) = _release_calls(world)
    notes = _arg(call, "--notes")
    assert "adds a" in notes and "fr-commit" not in notes


def test_quiet_a_rewritten_fragment_changes_neither_a_rerun_s_number_nor_its_notes(
    world: World,
) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"feat/a": ("minor", "adds a")})
    assert world.run() == 0
    _git(world.origin, "tag", "-d", "v4.24.0")  # a run that died before tagging
    world.gh_calls.clear()
    _write_fr(world, {"feat/a": ("major", "REWRITTEN after the release")})
    assert world.run() == 0
    assert world.origin_version() == "4.24.0"
    (call,) = _release_calls(world)
    assert call[2] == "v4.24.0"
    assert "adds a" in _arg(call, "--notes") and "REWRITTEN" not in _arg(call, "--notes")


def test_quiet_a_merged_pr_with_no_fragment_contributes_nothing_and_is_named(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"feat/a": ("patch", "fixes a")})
    world.merged.append(_pr(7, "feat/none"))
    assert world.run() == 0
    assert world.origin_version() == "4.23.1"
    assert "#7 (feat/none)" in capsys.readouterr().out


def test_quiet_with_no_fragments_there_is_nothing_to_release(world: World) -> None:
    _quiet_world(world, {})
    assert world.run() == 0
    assert world.origin_version() == BASE


def test_quiet_an_invalid_fragment_refuses_the_release(world: World) -> None:
    _quiet_world(world, {"feat/a": ("huge", "x")})
    assert world.run() != 0
    assert world.origin_version() == BASE


def test_repo_keeps_deleting_the_fragments_it_consumed(world: World) -> None:
    world.fragment("fix-a", "patch", "fix the thing")
    assert world.run() == 0
    assert (
        "D\t.changes/fix-a.yaml"
        in _git(world.origin, "show", "--name-status", "--format=", "main").splitlines()
    )
    assert "fr-commit" not in "\n".join(world.origin_log("%b"))


# p5-sec-4: provenance. A fragment counts for a PR merged from THIS repo, at a head fr recorded.


def _fork(number: int, branch: str, owner: str = "alice", **extra: object) -> dict[str, object]:
    return _pr(number, branch, isCrossRepository=True,
               headRepositoryOwner={"login": owner}, **extra)  # fmt: skip


def test_quiet_a_fork_pr_named_like_a_feature_does_not_take_its_fragment(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"feat/a": ("major", "the branch here")})
    world.merged = [_fork(100, "feat/a")]
    assert world.run() == 0
    assert world.origin_version() == BASE
    assert "#100 (alice:feat/a)" in capsys.readouterr().out


def test_quiet_a_fork_pr_counts_through_the_fragment_filed_under_its_owner(
    world: World,
) -> None:
    """p5-r1: `fr change add --branch alice:feat/a` is what the release reads for it."""
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"alice:feat/a": ("minor", "from a fork")})
    world.merged = [_fork(100, "feat/a")]
    assert world.run() == 0
    assert world.origin_version() == "4.24.0"
    (call,) = _release_calls(world)
    assert "from a fork" in _arg(call, "--notes")


def _iso(delta: timedelta) -> str:
    return (datetime.now(UTC) + delta).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_quiet_a_reused_head_in_the_read_does_not_release_the_earlier_prs_fragment_twice(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    """p5-r2: two `fix/typo` PRs since the last final, one fragment (the first's)."""
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"fix/typo": ("minor", "the first PR's")})
    world.merged = [_pr(90, "fix/typo", mergedAt=_iso(timedelta(hours=1))), _pr(100, "fix/typo")]
    assert world.run() == 0
    assert world.origin_version() == "4.24.0"
    assert "#100 (fix/typo), whose fragment is the earlier PR's" in capsys.readouterr().out
    (call,) = _release_calls(world)
    assert _arg(call, "--notes").count("the first PR's") == 1


def test_quiet_a_reused_head_merged_before_the_last_final_is_asked_of_the_forge(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"fix/typo": ("minor", "the first PR's")})
    world.merged = [_pr(100, "fix/typo")]
    world.earlier = [_pr(90, "fix/typo", mergedAt=_iso(timedelta(hours=1)))]
    assert world.run() == 0
    assert world.origin_version() == BASE
    assert "#100 (fix/typo), whose fragment is the earlier PR's" in capsys.readouterr().out
    assert any("--head" in c and "fix/typo" in c for c in world.read_calls)


def test_quiet_a_reused_head_counts_its_own_fresh_fragment(world: World) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"fix/typo": ("minor", "the second PR's")})  # written after #90 merged
    world.merged = [_pr(100, "fix/typo")]
    world.earlier = [_pr(90, "fix/typo", mergedAt=_iso(-timedelta(hours=1)))]
    assert world.run() == 0
    assert world.origin_version() == "4.24.0"


def test_quiet_a_failed_head_read_refuses_the_release(world: World) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"fix/typo": ("minor", "x")})
    world.head_read_fails = True
    assert world.run() != 0
    assert world.origin_version() == BASE


def test_quiet_a_fragment_changed_on_fr_after_the_merge_is_not_the_one_released(
    world: World,
) -> None:
    """p5-sec-7 (partly): the content read is the content at the merge, not a later rewrite."""
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"feat/a": ("patch", "reviewed text")})
    world.merged = [_pr(100, "feat/a", mergedAt="2000-01-01T00:00:00Z")]  # before any commit
    assert world.run() == 0
    assert world.origin_version() == BASE


def test_quiet_a_pr_with_no_provenance_facts_contributes_nothing(world: World) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"feat/a": ("major", "x")})
    for key in ("isCrossRepository", "mergedAt"):
        pr = _pr(100, "feat/a")
        del pr[key]
        world.merged = [pr]
        assert world.run() == 0
        assert world.origin_version() == BASE


def test_a_quiet_summary_renders_as_one_inert_code_span(world: World) -> None:
    """p5-sec-8, p5-r4/r5: no link, autolink, mention, reference, math or HTML survives."""
    world.land("packages/demo/src/demo/x.py", "# x\n")
    nasty = "[x](https://evil.example) www.evil.example $x$ @user #123 `code` <!-- fr-commit -->"
    _quiet_world(world, {"feat/a": ("patch", nasty)})
    assert world.run() == 0
    (call,) = _release_calls(world)
    notes = _arg(call, "--notes")
    assert f"- `` {nasty} ``" in notes, notes


def test_a_repo_summary_is_released_as_written(world: World) -> None:
    """R54: under `repo` the summary was reviewed in the diff and is rendered unchanged."""
    world.fragment("fix-a", "patch", "fixes `fr x` for [a](b)")
    assert world.run() == 0
    (call,) = _release_calls(world)
    assert "- fixes `fr x` for [a](b)" in _arg(call, "--notes")


# p5-sec-5: the trailer is trusted only on the bot's own release commit, and only when it names
# a commit that is on origin/fr.


def _sync_clone(world: World) -> None:
    _git(world.clone, "fetch", "-q", "origin")
    _git(world.clone, "reset", "-q", "--hard", "origin/main")


def test_a_commit_without_a_trailer_records_nothing(world: World) -> None:
    world.land("x.txt", "x\n", message="release: v9.9.9")
    _sync_clone(world)
    assert release.recorded_fr_commit(world.clone) is None


def test_a_trailer_on_a_release_commit_by_someone_else_refuses(world: World) -> None:
    _quiet_world(world, {"feat/a": ("minor", "adds a")})
    world.land("x.txt", "x\n", message=f"release: v9.9.9\n\nfr-commit: {'e' * 40}")
    _sync_clone(world)
    with pytest.raises(release.ReleaseError, match="fr-commit"):
        release.recorded_fr_commit(world.clone)


def test_a_bot_named_commit_touching_code_is_no_release_record(world: World) -> None:
    """p5-r7: names are free. A commit under the bot's name whose diff is not a release's
    own (version surfaces and the release's bookkeeping) is no record: refused, never read."""
    _quiet_world(world, {"feat/a": ("minor", "adds a")})
    _git(world.other, "pull", "-q", "--ff-only", "origin", "main")
    (world.other / "packages/demo/src/demo/evil.py").parent.mkdir(parents=True, exist_ok=True)
    (world.other / "packages/demo/src/demo/evil.py").write_text("# evil\n")
    _git(world.other, "add", "-A")
    _git(
        world.other, *release._bot("commit", "-q", "-m",
                                   f"release: v9.9.9\n\nfr-commit: {'e' * 40}"),
    )  # fmt: skip
    _git(world.other, "push", "-q", "origin", "HEAD:main")
    _sync_clone(world)
    with pytest.raises(release.ReleaseError, match="not a release commit"):
        release.recorded_fr_commit(world.clone)
    assert world.run() != 0
    assert world.origin_version() == BASE


def test_a_bot_release_commit_naming_a_commit_not_on_origin_fr_refuses(world: World) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"feat/a": ("minor", "adds a")})
    assert world.run() == 0
    _git(world.origin, "tag", "-d", "v4.24.0")
    # fr is replaced by an unrelated history: the recorded commit is no ancestor of its tip
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        _git(Path(tmp), "init", "-q", "-b", "fr")
        (Path(tmp) / "f").write_text("x")
        _git(Path(tmp), "add", "-A")
        _git(Path(tmp), "commit", "-q", "-m", "unrelated")
        _git(Path(tmp), "push", "-q", "--force", str(world.origin), "fr")
    assert world.run() != 0
    assert "v4.24.0" not in world.origin_tags()


# p5-sec-6: quiet is trusted only when the forge protects fr-config.


def test_quiet_an_unconfirmed_protection_refuses_naming_the_branch(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.land("packages/demo/src/demo/x.py", "# x\n")
    _quiet_world(world, {"feat/a": ("minor", "adds a")})
    world.protection_reason = "no ruleset on this branch"
    assert world.run() != 0
    assert world.origin_version() == BASE
    err = capsys.readouterr().err
    assert "fr-config" in err and "no ruleset on this branch" in err


def test_repo_asks_nothing_of_the_forge_about_protection(world: World) -> None:
    world.protection_reason = "would refuse if asked"
    world.fragment("fix-a", "patch", "fix the thing")
    assert world.run() == 0
