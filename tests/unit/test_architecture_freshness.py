"""Exercise the checker with local inputs only, never code from a state branch."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts
CHECK = Path(__file__).resolve().parents[2] / "scripts/check_architecture_freshness.py"
PIPELINE = "authored-src/pipeline.py"
FRAGMENT = "architecture/pipeline.html"
SOURCE = b"""\
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
old = (root / "authored-src/old/architecture-2026-10-02.html").read_bytes()
issues = json.loads((root / "facts.json").read_bytes())["issues"]
pinned = {10, 20, 30}
placed = pinned & {i["number"] for i in issues if i["state"] == "open"}
output = root / "architecture/pipeline.html"
assert not output.exists()
output.write_bytes(old + str(sorted(placed)).encode())
"""


@pytest.fixture
def snapshot(tmp_path: Path) -> Path:
    old = tmp_path / "authored-src/old/architecture-2026-10-02.html"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"then: [10, 20, 30]\nnow: ")
    (tmp_path / PIPELINE).write_bytes(SOURCE)
    issues = [{"number": 10, "state": "open"}, {"number": 20, "state": "closed"}]
    (tmp_path / "facts.json").write_text(json.dumps({"issues": issues}))
    (tmp_path / FRAGMENT).parent.mkdir()
    (tmp_path / FRAGMENT).write_bytes(old.read_bytes() + b"[10]")
    return tmp_path


def check(snapshot: Path, source: bytes = SOURCE) -> subprocess.CompletedProcess[str]:
    digest = hashlib.sha256(source).hexdigest()
    return subprocess.run(
        [sys.executable, CHECK, snapshot, "--pipeline-sha256", digest],
        capture_output=True,
        text=True,
    )


def test_stale_bytes_fail_without_repairing_snapshot(snapshot: Path) -> None:
    fragment = snapshot / FRAGMENT
    stale = fragment.read_bytes() + b"\n"
    fragment.write_bytes(stale)
    result = check(snapshot)
    assert result.returncode == 1, result.stderr
    for text in ("stale", FRAGMENT, PIPELINE, "facts.json", "rebuild"):
        assert text in result.stderr
    assert fragment.read_bytes() == stale


def test_current_names_closed_and_missing_pins(snapshot: Path) -> None:
    result = check(snapshot)
    assert result.returncode == 0, result.stderr
    assert "closed: #20" in result.stderr
    assert "missing: #30" in result.stderr
    assert hashlib.sha256((snapshot / FRAGMENT).read_bytes()).hexdigest() in result.stdout


def test_two_clean_builds_must_agree(snapshot: Path) -> None:
    source = SOURCE + b"output.write_text(str(root))\n"
    (snapshot / PIPELINE).write_bytes(source)
    result = check(snapshot, source)
    assert result.returncode == 1, result.stderr
    assert "not repeatable" in result.stderr and FRAGMENT in result.stderr


def test_matching_bytes_cannot_mask_counting_a_closed_pin(snapshot: Path) -> None:
    source = SOURCE.replace(b'== "open"', b'in ("open", "closed")')
    (snapshot / PIPELINE).write_bytes(source)
    fragment = snapshot / FRAGMENT
    fragment.write_bytes(fragment.read_bytes().replace(b"[10]", b"[10, 20]"))
    result = check(snapshot, source)
    assert result.returncode == 1, result.stderr
    assert "#20" in result.stderr and "placed" in result.stderr


def test_absent_fragment_needs_a_rebuild(snapshot: Path) -> None:
    fragment = snapshot / FRAGMENT
    fragment.unlink()
    result = check(snapshot)
    assert result.returncode == 1 and FRAGMENT in result.stderr and "rebuild" in result.stderr
    assert not fragment.exists()


def test_ambiguous_issue_number_is_not_last_write_wins(snapshot: Path) -> None:
    issues = [{"number": 10, "state": state} for state in ("closed", "open")]
    (snapshot / "facts.json").write_text(json.dumps({"issues": issues}))
    result = check(snapshot)
    assert result.returncode == 2 and "unique issue numbers" in result.stderr


def test_unreviewed_generator_is_not_run(snapshot: Path) -> None:
    marker = snapshot / "ran"
    (snapshot / PIPELINE).write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()")
    result = check(snapshot)
    assert result.returncode == 2 and "SHA256" in result.stderr
    assert not marker.exists()
