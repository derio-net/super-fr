"""The fake `gh` of operator-waits.sh's drive leg: merge-train-label-gate's (its world in
$FAKE_FORGE, its answers captured), plus the two reads only a LOOPING drive makes:

- `rate_limit`: the captured answer, tests/fixtures/rate_limit.json;
- a conditional read (`gh api -i`, with `If-None-Match` once an ETag is known): that gh's own
  answer behind a status line and an ETag of its bytes; the same ETag again is GitHub's 304,
  with gh's exit 1. So a pass is quiet exactly when nothing it probes changed.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
FORGE = HERE.parent / "merge-train-label-gate/bin/gh"
RATE_LIMIT = HERE.parents[2] / "fixtures/rate_limit.json"
CONDITION = "If-None-Match: "


def main(args: list[str]) -> int:
    if args == ["api", "rate_limit"]:
        print(RATE_LIMIT.read_text())
        return 0
    if args[:2] != ["api", "-i"]:
        return subprocess.run([sys.executable, str(FORGE), *args], check=False).returncode
    rest, known = args[2:], None
    if rest[0] == "-H" and rest[1].startswith(CONDITION):
        known, rest = rest[1].removeprefix(CONDITION), rest[2:]
    got = subprocess.run(
        [sys.executable, str(FORGE), "api", *rest], stdout=subprocess.PIPE, text=True, check=False
    )
    if got.returncode:
        return got.returncode
    etag = f'W/"{hashlib.sha256(got.stdout.encode()).hexdigest()}"'
    if etag == known:
        print(f"HTTP/2.0 304 Not Modified\nEtag: {etag}\n")
        print("gh: HTTP 304", file=sys.stderr)
        return 1
    print(f"HTTP/2.0 200 OK\nEtag: {etag}\n\n{got.stdout}", end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
