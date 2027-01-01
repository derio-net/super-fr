"""One field of one step of a workflow, for the scenarios that run ci.yml's own commands.

    python _ci_step.py <workflow.yml> <job> <step> <field>
    python _ci_step.py <workflow.yml> <job> --job <field>
    python _ci_step.py <workflow.yml> <job> --runs

<step> is a step's `name`, else its `with.name` (an artifact's), else a text its `uses`
contains; exactly one step must match.
<field> is a key (`run`, `if`, `uses`) or `<key>.<key>` (`with.path`, `env.RUN`). `--job`
reads it from the job itself, and `--runs` prints every `run` of the job.
Exit 1, naming what is missing, when the job, the step or the field is not there.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml


def main(argv: list[str]) -> int:
    workflow = yaml.safe_load(Path(argv[0]).read_text(encoding="utf-8"))
    job = workflow["jobs"].get(argv[1])
    if job is None:
        print(f"no job {argv[1]}", file=sys.stderr)
        return 1
    steps = job.get("steps", [])
    if argv[2] == "--runs":
        print("\n".join(str(s["run"]) for s in steps if "run" in s))
        return 0
    if argv[2] == "--job":
        found = [job]
    else:
        found = [s for s in steps if s.get("name") == argv[2]]
        found = found or [s for s in steps if (s.get("with") or {}).get("name") == argv[2]]
        found = found or [s for s in steps if argv[2] in str(s.get("uses", ""))]
    if len(found) != 1:
        print(f"{len(found)} steps of {argv[1]} match {argv[2]!r}", file=sys.stderr)
        return 1
    value: object = found[0]
    for part in argv[3].split(".", 1):
        if not isinstance(value, dict) or part not in value:
            print(f"{argv[2]!r} of {argv[1]} has no {argv[3]}", file=sys.stderr)
            return 1
        value = value[part]
    print(value)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
