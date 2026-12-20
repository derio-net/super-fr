"""Check a private, fixed snapshot of the super-fr architecture pipeline.

Review authored-src/pipeline.py first. Supply the SHA256 of that reviewed code,
not a digest obtained automatically from fetched state. This executes Python
with your privileges; the temporary directories are NOT a security sandbox.
CI uses only the controlled source in tests/unit/test_architecture_freshness.py.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

PIPELINE = Path("authored-src/pipeline.py")
OLD = Path("authored-src/old/architecture-2026-10-02.html")
FACTS = Path("facts.json")
FRAGMENT = Path("architecture/pipeline.html")
PROJECT = "derio-net/super-fr"

# Read the author's pin set before filtering and the set used for the displayed
# count. Historical diagrams also link closed issues; don't scrape the HTML.
BUILD = """
import json, runpy, sys
state = runpy.run_path(sys.argv[1], run_name="__main__")
with open("pins.json", "w") as f:
    json.dump([sorted(state["pinned"]), sorted(state["placed"])], f)
"""


def build(inputs: dict[Path, bytes]) -> tuple[bytes, set[int], set[int]]:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / OLD.parent).mkdir(parents=True)
        (root / FRAGMENT.parent).mkdir()
        for path, content in inputs.items():
            (root / path).write_bytes(content)
        subprocess.run(
            [sys.executable, "-IS", "-c", BUILD, PIPELINE],
            cwd=root,
            env={},
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        pinned, placed = json.loads((root / "pins.json").read_bytes())
        return (root / FRAGMENT).read_bytes(), set(pinned), set(placed)


def report(label: str, numbers: set[int]) -> None:
    if numbers:
        print(label + ":", ", ".join(f"#{n}" for n in sorted(numbers)), file=sys.stderr)


def check(snapshot: Path, digest: str) -> int:
    # Freeze bytes once, including the code we verify. Never copy a state tree,
    # its other programs, or a previous build into either clean directory.
    inputs = {path: (snapshot / path).read_bytes() for path in (PIPELINE, OLD, FACTS)}
    if hashlib.sha256(inputs[PIPELINE]).hexdigest() != digest:
        raise ValueError(f"{PIPELINE} SHA256 mismatch; review the source before running it")
    # The authored links hardcode this repository; a number alone is local to it.
    facts = json.loads(inputs[FACTS])
    issues = facts["issues"]
    if (
        facts["kind"] != "repo"
        or facts["scope"] != PROJECT.replace("/", "--")
        or facts["repos"] != [PROJECT]
        or not isinstance(issues, list)
        or any(issue["repo"] != PROJECT for issue in issues)
    ):
        raise ValueError(f"{FACTS}: expected a single {PROJECT} snapshot and its issues only")
    states = {issue["number"]: issue["state"] for issue in issues}
    if (
        len(states) != len(issues)
        or any(type(n) is not int or n < 1 for n in states)
        or not set(states.values()) <= {"open", "closed"}
    ):
        raise ValueError(f"{FACTS}: expected unique positive integer IDs and open/closed states")
    stored = snapshot / FRAGMENT
    expected = stored.read_bytes() if stored.is_file() else None
    first = build(inputs)
    if first != build(inputs):
        print(
            f"{FRAGMENT} not repeatable: fix {PIPELINE} for fixed {FACTS} and {OLD}",
            file=sys.stderr,
        )
        return 1
    output, pinned, placed = first
    missing = pinned - states.keys()
    closed = {n for n in pinned if states.get(n) == "closed"}
    report("closed", closed)
    report("missing", missing)
    wrong = placed ^ {n for n in pinned if states.get(n) == "open"}
    if wrong:
        report(f"{PIPELINE}: incorrect placed pins for {FACTS}", wrong)
        return 1
    if output != expected:
        print(
            f"stale or absent {stored}: rebuild with python -IS {PIPELINE} in a private copy "
            f"using the same {FACTS} and {OLD}; review the changes and rerun this check",
            file=sys.stderr,
        )
        return 1
    sha = hashlib.sha256(output).hexdigest()
    print(f"{FRAGMENT}: two identical builds, {len(placed)} placed, SHA256 {sha}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--pipeline-sha256", required=True, help="SHA256 of reviewed pipeline.py")
    args = parser.parse_args()
    try:
        return check(args.snapshot, args.pipeline_sha256)
    except subprocess.CalledProcessError as exc:
        parser.error(f"{PIPELINE} exited {exc.returncode}; inspect the build on a private copy")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(f"cannot check {args.snapshot} ({FACTS}, {PIPELINE}, {OLD}): {exc}")


if __name__ == "__main__":
    sys.exit(main())
