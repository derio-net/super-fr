"""The `usage` kind's 2 -> 3 migration (super-fr#2288, R3).

Version 3 adds an optional `unpriced` reason on a session. A version-2 file has
none, which reads as "no reason recorded", so the hop changes only the stamp. A
file that does not parse is refused and left byte-identical.
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts import ARTIFACT_KINDS, MIGRATIONS, run_migrations
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import read_version
from fr.usage.file import parse_usage

V2 = """schema_version: 2
run: r1
captures:
  - host: h-3f9a2c1e
    harness: claude-code
    mode: host-worktree
    captured_at: '2026-10-06T00:00:00+00:00'
    at: [deliver]
    sessions:
      - session: s-one
        models:
          claude-opus-5-5: {input: 1, cache_write: 0, cache_read: 0, output: 2, usd: null,
                            usd_source: none}
        activity: {}
        steps: {}
"""


def _seed(root: Path, text: str) -> Path:
    path = root / ARTIFACT_ROOT / "usage" / "r1.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_the_usage_kind_is_at_three_and_each_version_reaches_it_hop_by_hop() -> None:
    assert ARTIFACT_KINDS["usage"].current_version == 3
    assert [(m.from_version, m.to_version) for m in MIGRATIONS.chain("usage", 2)] == [(2, 3)]
    assert [(m.from_version, m.to_version) for m in MIGRATIONS.chain("usage", 1)] == [
        (1, 2),
        (2, 3),
    ]


def test_a_v2_file_is_stamped_three_and_its_body_is_untouched(tmp_path: Path) -> None:
    path = _seed(tmp_path, V2)

    report = run_migrations(tmp_path, dry_run=False)

    assert report.failed == (), report.failed
    assert read_version("usage", path) == 3
    assert path.read_text() == V2.replace("schema_version: 2", "schema_version: 3")
    assert parse_usage(path.read_text()).captures[0].sessions[0].unpriced is None


def test_a_v1_file_walks_both_hops_to_three(tmp_path: Path) -> None:
    v1 = V2.replace("schema_version: 2", "schema_version: 1")
    path = _seed(tmp_path, v1)

    report = run_migrations(tmp_path, dry_run=False)

    assert report.failed == (), report.failed
    assert read_version("usage", path) == 3
    assert path.read_text() == V2.replace("schema_version: 2", "schema_version: 3")


def test_an_unreadable_v2_file_is_refused_and_left_byte_identical(tmp_path: Path) -> None:
    broken = V2 + "nonsense_key: 1\n"
    path = _seed(tmp_path, broken)

    report = run_migrations(tmp_path, dry_run=False)

    assert [f.path for f in report.failed] == [path]
    assert "version-2" in report.failed[0].error
    assert path.read_text() == broken
