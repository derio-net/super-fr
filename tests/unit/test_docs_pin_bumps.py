"""A pin bump changes nothing a page describes (gh#1974): `fr docs check` does not call a
page stale for a workflow whose only change is which commit of the same action it runs."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.cli import app
from fr.docs.pins import pins_only
from typer.testing import CliRunner

from tests.unit.test_docs_cmd import PAGE, commit, git, repo  # noqa: F401 (a fixture)

OLD, NEW = "a" * 40, "b" * 40
WORKFLOW = f"""\
on: [push]
jobs:
  x:
    steps:
      - uses: actions/checkout@{OLD} # v7.0.1
        with:
          fetch-depth: 0
      - name: setup
        uses: astral-sh/setup-uv@{OLD} # v10.3.0
      - run: echo one
"""
BUMPED = WORKFLOW.replace(OLD, NEW).replace("v7.0.1", "v8.0.0").replace("v10.3.0", "v10.4.2")


def test_a_bump_of_every_pin_is_only_pins() -> None:
    assert pins_only(WORKFLOW, BUMPED)


def test_one_bumped_pin_is_only_pins() -> None:
    assert pins_only(WORKFLOW, WORKFLOW.replace(f"setup-uv@{OLD} # v10.3.0", f"setup-uv@{NEW}"))


def _uses(value: str) -> str:
    return f"      - uses: {value}\n"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (f'"a/b@{OLD}"', f'"a/b@{NEW}"'),
        (f"'a/b@{OLD}' # v4", f"'a/b@{NEW}' # v5"),
        (f"a/b@{OLD} # pin @v4", f"a/b@{NEW} # pin @v5"),
        (f"a/b@{OLD} # tag=v4.1.0", f"a/b@{NEW} # tag=v4.2.0"),
        (f"a/b@{OLD} # v4.1.0-rc.1", f"a/b@{NEW} # v4.1.0"),
        (f"a/b@{OLD} # ratchet:a/b@v4", f"a/b@{NEW} # ratchet:a/b@v5"),
        (f"a/b@{OLD} # v4.1.0 # zizmor: ignore", f"a/b@{NEW} # v4.2.0 # zizmor: ignore"),
        (f"a/b@{OLD} # release/v1", f"a/b@{NEW} # release/v2"),
        (f"a/b@{OLD}", f"a/b@{NEW} # v5"),
    ],
)
def test_the_spellings_pin_tools_write_are_pins(before: str, after: str) -> None:
    assert pins_only(_uses(before), _uses(after))


@pytest.mark.parametrize(
    ("before", "after"),
    [
        # a called workflow is what the caller does, not a tool it uses
        (f"o/r/.github/workflows/d.yml@{OLD} # v1", f"o/r/.github/workflows/d.yml@{NEW} # v2"),
        (f"o/r/.gitea/workflows/d.yml@{OLD}", f"o/r/.gitea/workflows/d.yml@{NEW}"),
        (f"o/r/.forgejo/workflows/d.yaml@{OLD}", f"o/r/.forgejo/workflows/d.yaml@{NEW}"),
        (f'"a/b@{OLD}"', f"'a/b@{NEW}'"),
        (f'"a/b@{OLD}"', f'"a/b@{NEW}'),
        (f"a/b@{OLD} # v4 # zizmor: ignore", f"a/b@{NEW} # v5"),
        (f"a/b@{OLD} # v4", f"a/b@{NEW} # v5 keeps its token"),
        (f"a/b@{OLD}#v4", f"a/b@{NEW}#v5"),  # no space: part of the value, not a comment
    ],
)
def test_the_spellings_that_are_not_only_a_pin(before: str, after: str) -> None:
    assert not pins_only(_uses(before), _uses(after))


@pytest.mark.parametrize(
    "after",
    [
        WORKFLOW,  # no line changed: not a pin bump (a mode change, say)
        BUMPED.replace("echo one", "echo two"),
        BUMPED.replace("fetch-depth: 0", "fetch-depth: 1"),
        BUMPED + "      - run: echo more\n",
        BUMPED.replace("        with:\n          fetch-depth: 0\n", ""),
        BUMPED.replace("actions/checkout@", "evil/checkout@"),  # another action
        BUMPED.replace("actions/checkout@", "actions/checkout/sub@"),
        BUMPED.replace(f"checkout@{NEW}", "checkout@v8"),  # a movable tag
        BUMPED.replace(f"checkout@{NEW}", f"checkout@{NEW[:39]}"),
        BUMPED.replace("# v8.0.0", "# v8.0.0 the checkout keeps its token"),
        BUMPED.replace("      - uses: actions", "        - uses: actions"),  # re-indented
        BUMPED.replace("      - uses: actions", "      # - uses: actions"),
    ],
)
def test_anything_else_is_a_change(after: str) -> None:
    assert not pins_only(WORKFLOW, after)


def test_a_tag_turned_into_a_sha_is_a_change() -> None:
    """How a workflow pins its actions is something a page can describe."""
    assert not pins_only(WORKFLOW.replace(f"checkout@{OLD}", "checkout@v7"), WORKFLOW)


@pytest.fixture
def pinned(repo: Path) -> Path:  # noqa: F811
    """`repo`, whose page also covers a workflow with two pins, on `main` and pushed."""
    git(repo, "checkout", "-q", "main")
    flow = repo / ".github" / "workflows" / "ci.yml"
    flow.parent.mkdir(parents=True)
    flow.write_text(WORKFLOW)
    (repo / "docs" / "a.md").write_text(PAGE.replace("src/*.py", ".github/**"))
    commit(repo)
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    git(repo, "checkout", "-q", "-B", "feature")
    return repo


def _check() -> tuple[int, str]:
    done = CliRunner().invoke(app, ["docs", "check"])
    return done.exit_code, done.output


def test_the_check_passes_a_pin_bump_of_a_covered_workflow(pinned: Path) -> None:
    (pinned / ".github" / "workflows" / "ci.yml").write_text(BUMPED)
    commit(pinned)
    code, out = _check()
    assert code == 0, out


def test_the_check_still_names_a_workflow_that_changed_beside_its_pins(pinned: Path) -> None:
    (pinned / ".github" / "workflows" / "ci.yml").write_text(BUMPED.replace("one", "two"))
    commit(pinned)
    code, out = _check()
    assert code == 1 and ".github/workflows/ci.yml" in out, out


def test_a_pin_shaped_line_outside_yaml_is_a_change(pinned: Path) -> None:
    """Only YAML holds a `uses:` that GitHub reads: a script printing one is behaviour."""
    script = pinned / ".github" / "gen.sh"
    script.write_text(WORKFLOW)
    git(pinned, "checkout", "-q", "main")
    commit(pinned)
    git(pinned, "push", "-q", "origin", "main")
    git(pinned, "checkout", "-q", "-B", "feature")
    script.write_text(BUMPED)
    commit(pinned)
    code, out = _check()
    assert code == 1 and ".github/gen.sh" in out, out


def test_a_covered_yaml_file_that_is_not_text_is_a_change(pinned: Path) -> None:
    (pinned / ".github" / "workflows" / "ci.yml").write_bytes(b"\xff\xfe\x00 not utf-8\n")
    commit(pinned)
    code, out = _check()
    assert code == 1 and ".github/workflows/ci.yml" in out, out


def test_a_moved_submodule_named_like_yaml_is_a_change(pinned: Path) -> None:
    """git has no text to show for it: the page is stale, the check is not broken."""
    first = git(pinned, "rev-parse", "HEAD").strip()
    git(pinned, "checkout", "-q", "main")
    git(pinned, "update-index", "--add", "--cacheinfo", f"160000,{first},.github/sub.yml")
    git(pinned, "commit", "-qm", "submodule")
    git(pinned, "push", "-q", "origin", "main")
    git(pinned, "checkout", "-q", "-B", "feature")
    git(pinned, "update-index", "--cacheinfo", f"160000,{'c' * 40},.github/sub.yml")
    git(pinned, "commit", "-qm", "moved")
    code, out = _check()
    assert code == 1 and ".github/sub.yml" in out, out
