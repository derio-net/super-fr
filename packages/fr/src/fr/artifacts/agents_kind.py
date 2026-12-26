"""Migrations of the `agents` artifact kind (spec 2026-10-07-cloud-triage R19, §H).

A rendered agent is never edited in place: its body is the canonical agent shipped in
the installed `fr` wheel, so every way of moving one re-renders it from there
(`fr.agents.render_agent`), atomically, and refuses — leaving the file byte-identical —
one whose name fr does not ship.

- **The re-render migration.** `rerender_migration(from, to)` is the `SchemaMigration`
  a version bump registers. None is registered at version 1 (the kind was born there);
  **the first release that changes either canonical agent moves the kind's
  `current_version` in `fr.artifacts.registry` and registers
  `MIGRATIONS.register(rerender_migration(1, 2))` here** — the tripwire
  `tests/unit/test_tripwire_agents_data.py` refuses the changed agent until it does.
- **The unstamped repair.** An agent file without `fr_artifact_version` reads as
  version 1 (property 1 of the registry), so no schema step would ever reach it, yet
  `fr validate artifacts` fails it. The repair re-renders it at the current version, so
  `fr migrate artifacts --yes` is the one fix for every state the validator reports.
"""

from __future__ import annotations

import re
from pathlib import Path

from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.registry import AGENTS_STAMP_KEY, ArtifactStampError, _read_front_matter_key
from fr.artifacts.runner import MIGRATIONS, Repair, SchemaMigration

KIND = "agents"


def _declared_name(path: Path) -> str | None:
    """The `name:` line of *path*'s leading front matter, or `None`."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return None
    head = re.match(r"---\n(.*?)\n---\n", text, re.S)
    found = re.search(r"(?m)^name: *([\w-]+) *$", head.group(1)) if head else None
    return found.group(1) if found else None


def _shipped_name(path: Path) -> str:
    """The shipped agent *path* holds: its file name, or, when the name says nothing about an
    agent (not `fr-*`: the scratch copy an in-memory migration runs on, `artifact.md`), the
    `name:` of its front matter. A repo's own `fr-*.md` is never taken for a shipped one
    (p7-r5)."""
    from fr.agents import AGENT_NAMES

    if path.stem in AGENT_NAMES:
        return path.stem
    if not path.stem.startswith("fr-"):
        named = _declared_name(path)
        if named in AGENT_NAMES:
            return named
    raise ValueError(
        f"{path.name}: {path.stem!r} is not an agent fr ships "
        f"({', '.join(AGENT_NAMES)}); left as it is"
    )


def rerender(path: Path, version: int) -> None:
    """Rewrite `path` as this fr renders it at `version`. Raises, writing nothing, for a
    name fr does not ship."""
    from fr.agents import render_agent

    write_text_atomic(path, render_agent(_shipped_name(path), version))


def rerender_migration(from_version: int, to_version: int) -> SchemaMigration:
    """The `agents` hop `from_version -> to_version`: re-render from the installed wheel."""

    def fn(path: Path) -> None:
        rerender(path, to_version)

    return SchemaMigration(
        kind=KIND,
        from_version=from_version,
        to_version=to_version,
        fn=fn,
        description=f"agents {from_version} -> {to_version}: re-render from the installed fr",
    )


def _unstamped(path: Path) -> bool:
    from fr.agents import AGENT_NAMES

    if path.stem not in AGENT_NAMES:
        return False  # a repo's own `fr-*.md`, not the kind's (p7-r5)
    try:
        return _read_front_matter_key(path, AGENTS_STAMP_KEY) is None
    except ArtifactStampError:
        return True  # broken front matter: re-rendering is the fix


def _render_current(path: Path) -> None:
    from fr.artifacts.registry import ARTIFACT_KINDS

    rerender(path, ARTIFACT_KINDS[KIND].current_version)


MIGRATIONS.register(rerender_migration(1, 2))
"""1 -> 2: `fr-spec-reviewer` checks the Test Plan heading is exactly `## Test Plan`
(super-fr#1315)."""

MIGRATIONS.register(rerender_migration(2, 3))
"""2 -> 3: `fr-spec-reviewer` reviews against the repo's settings and raises nothing a
setting turned off (spec 2026-11-04-repo-feature-settings R15)."""

MIGRATIONS.register(rerender_migration(3, 4))
"""3 -> 4: `fr-phase-executor` pushes with `fr push`, never `git push` (spec
2026-11-04-repo-feature-settings R12)."""

MIGRATIONS.register(rerender_migration(4, 5))
"""4 -> 5: both agents tell their reader it may add (or suggest) a review lens (spec
2026-11-12-review-lenses R14)."""

MIGRATIONS.register(rerender_migration(5, 6))
"""5 -> 6: `fr-phase-executor` runs the fast tier as its last act, and returns
`tests_log: none`, when its brief carries `tests.mode: ci` (spec
2026-11-19-local-suite-cost R8)."""

MIGRATIONS.register(rerender_migration(6, 7))
"""6 -> 7: `fr-spec-reviewer` checks the spec's `## Design shape` against the codebase and
the spec's own Design (spec 2026-11-24-show-me-visuals R13)."""

MIGRATIONS.register(rerender_migration(7, 8))
"""7 -> 8: `fr-spec-reviewer` ends its return with a fenced `review-findings` block of its
`s<k>` ids, which fr checks at resolve (spec 2026-11-29-batch-ci-evidence-truth R10)."""

MIGRATIONS.register(rerender_migration(8, 9))
"""8 -> 9: `fr-spec-reviewer` reports a post-merge operator step written as spec prose as an
in-scope finding naming `ops.yaml` (spec 2026-12-01-post-merge-steps R6)."""

MIGRATIONS.register(rerender_migration(9, 10))
"""9 -> 10: `fr-spec-reviewer` names the spec journal and the records directory by the
variables `fr settings paths --shell` prints, not by a repo-relative path (spec
2026-12-03-metadata-off-product-branch R19)."""

MIGRATIONS.register(rerender_migration(10, 11))
"""10 -> 11: `fr-phase-executor` says what omp does in its dispatch-isolation, no-dispatch and
long-command clauses (spec 2026-12-15-omp-harness R20)."""

MIGRATIONS.register(rerender_migration(11, 12))
"""11 -> 12: both agents name the shipped `docs-accuracy` lens among the lenses a reader may
add or suggest (spec 2026-12-docs-placement-accuracy R13)."""

MIGRATIONS.register(rerender_migration(12, 13))
"""12 -> 13: `fr-phase-executor` runs a suite in a form that keeps the suite's exit status and
records it outside the log, and never under `timeout` (super-fr#1942)."""

MIGRATIONS.register(rerender_migration(13, 14))
"""13 -> 14: `fr-spec-reviewer` sends an import into the wave driver's own state to `ops.yaml`
too: no driver does it (super-fr#2254)."""

MIGRATIONS.register(
    Repair(
        kind=KIND,
        name="agents-unstamped",
        applies=_unstamped,
        fn=_render_current,
        description="agents: re-render an unstamped agent from the installed fr",
    )
)
